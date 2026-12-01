package com.ssafy.kimpplanner.ai.service;

import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;

import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

import com.ssafy.kimpplanner.ai.dto.ToolResult;

import lombok.extern.slf4j.Slf4j;

/**
 * 거래소 공개 API 연동 및 김프 계산 서비스.
 *
 * - 빗썸 원화 시세 + 바이낸스 USDT 현물 시세(실패 시 OKX 폴백) + Frankfurter 원/달러 기준환율
 * - 키별 TTL 캐시 + Single-flight 잠금으로 동시 요청이 공개 API 한도를 초과하지 않도록 보호
 * - 김프 절댓값이 10% 이상이면 동명이인 코인 가능성으로 판단 보류 플래그(suspect_premium) 부여
 */
@Slf4j
@Service
public class ExchangeMarketService {

	private static final ZoneId KST = ZoneId.of("Asia/Seoul");
	private static final String BITHUMB = "https://api.bithumb.com";
	private static final List<String> BINANCE_HOSTS = List.of("https://api.binance.com", "https://data-api.binance.vision");
	private static final String OKX_TICKERS = "https://www.okx.com/api/v5/market/tickers?instType=SPOT";
	private static final String FRANKFURTER = "https://api.frankfurter.dev/v2/rate/usd/krw";
	private static final double SUSPECT_PREMIUM_THRESHOLD = 10.0;

	private final RestClient restClient;
	private final ConcurrentHashMap<String, CacheEntry> cache = new ConcurrentHashMap<>();
	/** Java 21 가상 스레드 환경에서 블로킹 HTTP I/O 시 캐리어 OS 스레드 Pinning 을 막기 위해 synchronized 대신 ReentrantLock 사용 */
	private final ConcurrentHashMap<String, ReentrantLock> keyLocks = new ConcurrentHashMap<>();

	public ExchangeMarketService(@Qualifier("exchangeRestClient") RestClient exchangeRestClient) {
		this.restClient = exchangeRestClient;
	}

	private record CacheEntry(long expiresAtMs, Object value) {
	}

	private record TickerRow(double krw, Double value24h) {
	}

	private record ForeignTickers(Map<String, Double> prices, String source) {
	}

	private record FxRate(double rate, String date, String source) {
	}

	@SuppressWarnings("unchecked")
	private <T> T cached(String key, long ttlSeconds, Supplier<T> loader) {
		long now = System.currentTimeMillis();
		CacheEntry hit = cache.get(key);
		if (hit != null && hit.expiresAtMs() > now) {
			return (T) hit.value();
		}
		ReentrantLock lock = keyLocks.computeIfAbsent(key, k -> new ReentrantLock());
		lock.lock();
		try {
			now = System.currentTimeMillis();
			hit = cache.get(key);
			if (hit != null && hit.expiresAtMs() > now) {
				return (T) hit.value();
			}
			T loaded = loader.get();
			cache.put(key, new CacheEntry(now + ttlSeconds * 1000L, loaded));
			return loaded;
		} finally {
			lock.unlock();
		}
	}

	public ToolResult<Map<String, Object>> getPremiumCandidates(List<String> symbols, Integer limit,
			List<String> exclude, String targetDate) {
		int safeLimit = limit == null ? 10 : limit;
		if (safeLimit < 1 || safeLimit > 100) {
			return ToolResult.fail("BAD_ARGUMENT", "limit 은 1~100 사이여야 합니다.");
		}

		LocalDate today = LocalDate.now(KST);
		LocalDate requested = today;
		if (targetDate != null && !targetDate.isBlank()) {
			try {
				requested = LocalDate.parse(targetDate.strip());
			} catch (DateTimeParseException e) {
				return ToolResult.fail("BAD_ARGUMENT", "targetDate 는 YYYY-MM-DD 형식이어야 합니다.");
			}
		}

		Map<String, TickerRow> domestic;
		try {
			domestic = cached("bithumb.ticker", 10, this::fetchBithumbKrw);
		} catch (Exception e) {
			log.warn("빗썸 시세 조회 실패: {}", e.getMessage());
			return ToolResult.fail("UPSTREAM_ERROR", "빗썸 시세를 가져오지 못했습니다.");
		}

		ForeignTickers foreign;
		try {
			foreign = cached("foreign.ticker", 10, this::fetchForeignUsdt);
		} catch (Exception e) {
			log.warn("해외 거래소 시세 조회 실패: {}", e.getMessage());
			return ToolResult.fail("UPSTREAM_ERROR", "해외 거래소 시세를 가져오지 못했습니다.");
		}

		FxRate fx;
		try {
			fx = cached("fx.usdkrw", 3600, this::fetchUsdKrw);
		} catch (Exception e) {
			log.warn("기준환율 조회 실패: {}", e.getMessage());
			return ToolResult.fail("NO_FX", "원/달러 기준환율을 확보하지 못해 김프를 계산할 수 없습니다.");
		}

		Set<String> listed = new HashSet<>();
		for (String sym : domestic.keySet()) {
			if (!"USDT".equals(sym) && foreign.prices().containsKey(sym)) {
				listed.add(sym);
			}
		}

		List<String> pool;
		List<String> notListed = new ArrayList<>();
		if (symbols != null && !symbols.isEmpty()) {
			List<String> wanted = symbols.stream()
					.filter(s -> s != null && !s.isBlank())
					.map(s -> s.strip().toUpperCase())
					.distinct()
					.toList();
			pool = new ArrayList<>();
			for (String w : wanted) {
				if (listed.contains(w)) pool.add(w);
				else notListed.add(w);
			}
			if (pool.isEmpty()) {
				return ToolResult.fail("NOT_LISTED", String.join(", ", wanted) + " 는 빗썸·바이낸스 양쪽에서 거래되는 코인이 아닙니다.");
			}
		} else {
			Set<String> skip = new HashSet<>();
			if (exclude != null) {
				exclude.stream().filter(s -> s != null && !s.isBlank()).forEach(s -> skip.add(s.strip().toUpperCase()));
			}
			pool = listed.stream()
					.filter(s -> !skip.contains(s))
					.sorted(Comparator.comparingDouble((String s) -> {
						Double v = domestic.get(s).value24h();
						return v == null ? 0.0 : v;
					}).reversed())
					.limit(safeLimit)
					.toList();
			if (pool.isEmpty()) {
				return ToolResult.fail("NO_DATA", "더 살펴볼 후보 코인이 없습니다.");
			}
		}

		List<Map<String, Object>> rows = new ArrayList<>();
		for (String sym : pool) {
			double krw = domestic.get(sym).krw();
			double usdt = foreign.prices().get(sym);
			double premium = Math.round(((krw / (usdt * fx.rate())) - 1.0) * 100_000.0) / 1000.0;

			Map<String, Object> row = new LinkedHashMap<>();
			row.put("symbol", sym);
			row.put("krw_price", krw);
			row.put("usdt_price", usdt);
			row.put("premium_pct", premium);
			row.put("trade_value_24h_krw", domestic.get(sym).value24h());
			row.put("suspect_premium", Math.abs(premium) >= SUSPECT_PREMIUM_THRESHOLD);
			rows.add(row);
		}

		boolean estimated = !requested.equals(today);
		Map<String, Object> data = new LinkedHashMap<>();
		data.put("basis_time", ZonedDateTime.now(KST).withNano(0).format(DateTimeFormatter.ISO_OFFSET_DATE_TIME));
		data.put("requested_date", requested.toString());
		data.put("is_estimated", estimated);
		data.put("estimate_note", estimated
				? requested + " 시세는 미리 알 수 없어 지금 시세로 계산했습니다. 실행 시점 김프는 달라집니다."
				: null);
		data.put("fx", Map.of("rate", fx.rate(), "date", fx.date() == null ? "" : fx.date(), "source", fx.source()));
		data.put("foreign_source", foreign.source());
		data.put("candidates", rows);
		data.put("not_listed", notListed);
		return ToolResult.ok(data);
	}

	public ToolResult<Map<String, Object>> getTransferStatus(String symbol) {
		String sym = symbol == null ? "" : symbol.strip().toUpperCase();
		if (sym.isBlank()) {
			return ToolResult.fail("BAD_ARGUMENT", "symbol 은 필수입니다.");
		}

		Map<String, List<Map<String, Object>>> allStatus;
		try {
			allStatus = cached("bithumb.status", 60, this::fetchBithumbStatus);
		} catch (Exception e) {
			log.warn("빗썸 입출금 상태 조회 실패: {}", e.getMessage());
			return ToolResult.fail("UPSTREAM_ERROR", "빗썸 입출금 현황을 가져오지 못했습니다.");
		}

		List<Map<String, Object>> nets = allStatus.get(sym);
		if (nets == null || nets.isEmpty()) {
			return ToolResult.fail("NO_STATUS", sym + " 의 입출금 상태가 빗썸 응답에 없어 판단하지 않습니다.");
		}

		List<Map<String, Object>> networks = new ArrayList<>();
		boolean depositOk = false;
		boolean withdrawalOk = false;
		boolean anyKnown = false;

		for (Map<String, Object> raw : nets) {
			Boolean dep = parseFlag(raw.get("deposit_status"));
			Boolean wd = parseFlag(raw.get("withdrawal_status"));
			if (dep != null || wd != null) anyKnown = true;
			if (Boolean.TRUE.equals(dep)) depositOk = true;
			if (Boolean.TRUE.equals(wd)) withdrawalOk = true;

			Map<String, Object> net = new LinkedHashMap<>();
			net.put("net_type", raw.get("net_type") == null ? sym : String.valueOf(raw.get("net_type")));
			net.put("deposit", dep);
			net.put("withdrawal", wd);
			networks.add(net);
		}

		if (!anyKnown) {
			return ToolResult.fail("NO_STATUS", sym + " 의 입출금 상태 값이 비어 있어 판단하지 않습니다.");
		}

		List<Map<String, Object>> warnings;
		try {
			String market = "KRW-" + sym;
			warnings = cached("bithumb.warnings", 60, this::fetchBithumbWarnings).stream()
					.filter(w -> market.equals(w.get("market")))
					.map(w -> {
						Map<String, Object> m = new LinkedHashMap<>();
						m.put("type", w.get("warning_type"));
						m.put("step", w.get("warning_step"));
						m.put("end_date", w.get("end_date"));
						return m;
					})
					.toList();
		} catch (Exception e) {
			warnings = null; // 경보 미확인(null)과 경보 없음([])을 명확히 구분
		}

		Map<String, Object> data = new LinkedHashMap<>();
		data.put("symbol", sym);
		data.put("networks", networks);
		data.put("deposit_ok", depositOk);
		data.put("withdrawal_ok", withdrawalOk);
		data.put("warnings", warnings);
		data.put("source", "빗썸 공개 API (assetsstatus · virtual_asset_warning)");
		data.put("note", "바이낸스 쪽 입출금 상태는 공개 API 로 확인할 수 없습니다.");
		return ToolResult.ok(data);
	}

	public ToolResult<Map<String, Object>> searchExchangeNotices(String symbol, String keyword) {
		String sym = symbol == null ? "" : symbol.strip().toUpperCase();
		String kw = keyword == null ? "" : keyword.strip();
		if (sym.isBlank() && kw.isBlank()) {
			return ToolResult.fail("BAD_ARGUMENT", "symbol 과 keyword 중 하나는 필요합니다.");
		}

		List<Map<String, Object>> rows;
		try {
			rows = cached("bithumb.notices", 120, this::fetchBithumbNotices);
		} catch (Exception e) {
			log.warn("빗썸 공지 조회 실패: {}", e.getMessage());
			return ToolResult.fail("UPSTREAM_ERROR", "빗썸 공지를 가져오지 못했습니다.");
		}

		List<Map<String, Object>> found = new ArrayList<>();
		for (Map<String, Object> r : rows) {
			String title = r.get("title") == null ? "" : String.valueOf(r.get("title"));
			boolean hitSym = !sym.isBlank() && (title.contains("(" + sym + ")") || (" " + title + " ").contains(" " + sym + " "));
			boolean hitKw = !kw.isBlank() && title.contains(kw);
			if (hitSym || hitKw) {
				Map<String, Object> item = new LinkedHashMap<>();
				item.put("title", title);
				item.put("published_at", r.get("published_at"));
				item.put("url", r.get("pc_url"));
				item.put("categories", r.get("categories"));
				found.add(item);
			}
		}

		String query = (sym + " " + kw).strip();
		if (found.isEmpty()) {
			return ToolResult.fail("NO_RESULT", "빗썸 최근 공지 " + rows.size() + "건 중 '" + query + "' 관련 공지가 없습니다.");
		}

		Map<String, Object> data = new LinkedHashMap<>();
		data.put("query", query);
		data.put("searched", rows.size());
		data.put("notices", found);
		data.put("source", "빗썸 공지 (api.bithumb.com/v1/notices)");
		return ToolResult.ok(data);
	}

	@SuppressWarnings("unchecked")
	private Map<String, TickerRow> fetchBithumbKrw() {
		Map<String, Object> body = restClient.get()
				.uri(BITHUMB + "/public/ticker/ALL_KRW")
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (body == null || !"0000".equals(String.valueOf(body.get("status")))) {
			throw new IllegalStateException("bithumb ticker status");
		}
		Map<String, Object> data = (Map<String, Object>) body.get("data");
		Map<String, TickerRow> out = new HashMap<>();
		if (data != null) {
			for (Map.Entry<String, Object> entry : data.entrySet()) {
				if (entry.getValue() instanceof Map<?, ?> row) {
					Double price = parsePositiveDouble(row.get("closing_price"));
					if (price != null) {
						out.put(entry.getKey().toUpperCase(),
								new TickerRow(price, parsePositiveDouble(row.get("acc_trade_value_24H"))));
					}
				}
			}
		}
		return out;
	}

	private ForeignTickers fetchForeignUsdt() {
		RuntimeException last = null;
		for (String host : BINANCE_HOSTS) {
			try {
				List<Map<String, Object>> tickers = restClient.get()
						.uri(host + "/api/v3/ticker/price")
						.retrieve()
						.body(new ParameterizedTypeReference<>() {
						});
				if (tickers == null || tickers.isEmpty()) continue;

				Map<String, Double> prices = new HashMap<>();
				for (Map<String, Object> row : tickers) {
					String sym = row.get("symbol") == null ? "" : String.valueOf(row.get("symbol"));
					Double price = parsePositiveDouble(row.get("price"));
					if (sym.endsWith("USDT") && sym.length() > 4 && price != null) {
						prices.put(sym.substring(0, sym.length() - 4), price);
					}
				}
				return new ForeignTickers(prices, "Binance");
			} catch (RuntimeException e) {
				last = e;
			}
		}

		// 바이낸스 응답 실패 시 OKX 공개 API 로 자동 폴백
		Map<String, Object> okx = restClient.get()
				.uri(OKX_TICKERS)
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (okx == null || !"0".equals(String.valueOf(okx.get("code")))) {
			throw new IllegalStateException("foreign ticker unavailable", last);
		}
		@SuppressWarnings("unchecked")
		List<Map<String, Object>> rows = (List<Map<String, Object>>) okx.get("data");
		Map<String, Double> prices = new HashMap<>();
		if (rows != null) {
			for (Map<String, Object> row : rows) {
				String instId = row.get("instId") == null ? "" : String.valueOf(row.get("instId"));
				Double price = parsePositiveDouble(row.get("last"));
				Double vol = parsePositiveDouble(row.get("vol24h"));
				if (instId.endsWith("-USDT") && instId.length() > 5 && price != null && vol != null) {
					prices.put(instId.substring(0, instId.length() - 5), price);
				}
			}
		}
		return new ForeignTickers(prices, "OKX (바이낸스 응답 실패로 대체)");
	}

	private FxRate fetchUsdKrw() {
		Map<String, Object> body = restClient.get()
				.uri(FRANKFURTER)
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (body == null || !"USD".equals(body.get("base")) || !"KRW".equals(body.get("quote"))) {
			throw new IllegalStateException("unexpected fx response");
		}
		Double rate = parsePositiveDouble(body.get("rate"));
		if (rate == null) {
			throw new IllegalStateException("missing fx rate");
		}
		String date = body.get("date") == null ? null : String.valueOf(body.get("date"));
		return new FxRate(rate, date, "Frankfurter 공개 기준환율");
	}

	@SuppressWarnings("unchecked")
	private Map<String, List<Map<String, Object>>> fetchBithumbStatus() {
		Map<String, Object> body = restClient.get()
				.uri(BITHUMB + "/public/assetsstatus/multichain/ALL")
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (body == null || !"0000".equals(String.valueOf(body.get("status"))) || !(body.get("data") instanceof List<?> list)) {
			throw new IllegalStateException("bithumb status error");
		}
		Map<String, List<Map<String, Object>>> out = new HashMap<>();
		for (Object item : list) {
			if (item instanceof Map<?, ?> raw && raw.get("currency") != null) {
				String cur = String.valueOf(raw.get("currency")).toUpperCase();
				out.computeIfAbsent(cur, k -> new ArrayList<>()).add((Map<String, Object>) raw);
			}
		}
		return out;
	}

	private List<Map<String, Object>> fetchBithumbWarnings() {
		List<Map<String, Object>> body = restClient.get()
				.uri(BITHUMB + "/v1/market/virtual_asset_warning")
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (body == null) {
			throw new IllegalStateException("bithumb warnings error");
		}
		return body;
	}

	private List<Map<String, Object>> fetchBithumbNotices() {
		List<Map<String, Object>> body = restClient.get()
				.uri(BITHUMB + "/v1/notices?count=20")
				.retrieve()
				.body(new ParameterizedTypeReference<>() {
				});
		if (body == null) {
			throw new IllegalStateException("bithumb notices error");
		}
		return body;
	}

	private static Double parsePositiveDouble(Object value) {
		if (value == null) return null;
		try {
			double d = Double.parseDouble(String.valueOf(value));
			return d > 0 ? d : null;
		} catch (NumberFormatException e) {
			return null;
		}
	}

	private static Boolean parseFlag(Object value) {
		if (value == null) return null;
		String s = String.valueOf(value).strip();
		if (s.isEmpty()) return null;
		try {
			return Integer.parseInt(s) == 1;
		} catch (NumberFormatException e) {
			return null;
		}
	}
}
