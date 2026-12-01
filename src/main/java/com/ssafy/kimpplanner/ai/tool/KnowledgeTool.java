package com.ssafy.kimpplanner.ai.tool;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.ai.dto.ToolResult;

/**
 * 공식 규정·김프 도메인 용어 근거 검색 Tool.
 *
 * - 실시간 시세·김프·입출금 상태는 절대 문서로 색인하지 않는다(색인 순간 과거값이 되므로 MarketTool 로 실시간 조회).
 * - 외부 Vector DB(Redis/Chroma)가 없는 로컬·테스트 환경에서도 일관되게 동작하도록
 *   허용 목록 기반 도메인 문서 코퍼스에 핵심어 매칭 스코어링을 적용한다.
 */
@Component
public class KnowledgeTool {

	private static final Pattern TOKEN = Pattern.compile("[가-힣A-Za-z0-9]{2,}");

	private record KnowledgeDoc(String id, String title, String sourceType, String source, List<String> symbols,
			List<String> tags, String content) {
	}

	private static final List<KnowledgeDoc> CORPUS = List.of(
			new KnowledgeDoc(
					"kimp-glossary",
					"김치 프리미엄(김프) 계산식과 방향별 유불리",
					"서비스 자체 설명",
					"service://kimp-planner/glossary",
					List.of(),
					List.of("김프", "김치프리미엄", "환율", "테더", "usdt", "계산", "유리", "불리", "수수료", "역산"),
					"김치 프리미엄(김프)은 빗썸 원화 가격 ÷ (바이낸스 USDT 가격 × 원/달러 기준환율) − 1 로 계산한다. "
							+ "원/달러 기준환율 대신 국내 USDT/KRW 체결가를 쓰면 테더에 이미 붙은 국내 프리미엄이 상쇄되어 김프가 0에 가깝게 나온다. "
							+ "국내→해외(to_foreign) 송금은 국내에서 김프만큼 비싸게 매수하므로 김프가 낮을수록(음수일수록) 유리하고, "
							+ "해외→국내(to_domestic) 송금은 김프가 높을수록 유리하다. "
							+ "출금 수수료와 전송 시간은 공개 API로 알 수 없어 수수료를 지어내지 않고 '수수료가 이 금액보다 작아야 이득'이라는 손익분기 기준만 역산한다."),
			new KnowledgeDoc(
					"travel-rule",
					"특정금융정보법 시행령 개정: 트래블룰(자금이동규칙) 및 해외 이전 제한",
					"정부 보도자료 (금융위원회)",
					"https://www.korea.kr/news/policyNewsView.do?newsId=148969860",
					List.of(),
					List.of("트래블룰", "특금법", "해외송금", "규정", "신고", "가상자산사업자", "출금", "화이트리스트"),
					"특정금융정보법에 따라 국내 가상자산사업자(빗썸 등)에서 해외 거래소(바이낸스 등)로 가상자산을 이전할 때 "
							+ "송·수신인 정보 확인(트래블룰) 및 본인 지갑 주소 사전 등록(화이트리스트) 절차가 요구된다. "
							+ "미등록 지갑이나 미지원 해외 거래소로의 출금은 거절되거나 반환 처리될 수 있으므로 송금 전 거래소별 트래블룰 지원 여부를 반드시 확인해야 한다."),
			new KnowledgeDoc(
					"fx-regulation",
					"외국환거래규정: 무증빙 해외송금 한도 및 외환 규제 유의사항",
					"정부 보도자료 (기획재정부)",
					"https://www.korea.kr/briefing/pressReleaseView.do?newsId=156574043",
					List.of(),
					List.of("외국환", "외국환거래규정", "한도", "10만달러", "무증빙", "해외송금", "환치기", "규제"),
					"외국환거래규정 개정으로 무증빙 해외송금 한도가 연 10만 달러로 확대되었으나, "
							+ "가상자산을 이용한 반복적인 국경 간 차익거래나 제3자 대리 송금은 외국환거래법 위반(미신고 자본거래·환치기 등) 소지가 있다. "
							+ "실제 송금 실행 전 최신 법령과 거래소 정책을 직접 확인해야 한다."),
			new KnowledgeDoc(
					"bithumb-warning",
					"거래소 입출금 중단과 투자 경보가 김프에 미치는 영향",
					"서비스 자체 설명",
					"service://kimp-planner/glossary#warning",
					List.of(),
					List.of("입출금", "중단", "가두리", "경보", "투자경보", "급등락", "유의", "빗썸"),
					"거래소가 특정 코인의 입금 또는 출금을 중단하면 국내와 해외 간 차익거래 경로가 막혀(일명 가두리 현상) 김프가 평소보다 크게 벌어질 수 있다. "
							+ "빗썸 투자 경보는 가격 급등락, 거래량 급증, 입금량 급증, 글로벌 시세 차이, 소수 계정 거래 집중 같은 이상 징후 시 지정되며, "
							+ "이 서비스는 입출금 중단 또는 투자 경보가 걸린 코인을 송금 추천 대상에서 제외한다."),
			new KnowledgeDoc(
					"eth-gas",
					"이더리움(ETH) 네트워크 가스와 전송 수수료 구조",
					"프로젝트 공식 가이드",
					"https://ethereum.org/en/developers/docs/gas/",
					List.of("ETH"),
					List.of("이더리움", "eth", "가스", "gas", "수수료", "네트워크", "erc20"),
					"이더리움 네트워크는 트랜잭션 처리에 가스(Gas) 수수료가 필요하며 네트워크 혼잡도에 따라 수수료가 크게 변동한다. "
							+ "동일 코인이라도 거래소가 지원하는 멀티체인 네트워크(예: ERC-20 vs L2/타 체인)에 따라 출금 수수료와 입금 소요 시간이 다르므로 "
							+ "송금 전 빗썸과 바이낸스 양쪽이 동일한 네트워크를 지원하는지 확인해야 한다."));

	@Tool(description = """
			김프가 생기는 이유, 계산식, 해외송금 한도·트래블룰 같은 규정, 투자 경보·입출금 중단 배경 지식처럼
			실시간 시세 API로는 알 수 없는 공식 문서·도메인 근거를 검색한다.
			문서 속 숫자는 작성 시점 기준이며 현재 시세 조회용으로 쓰지 않는다.
			""")
	public ToolResult<Map<String, Object>> searchOfficialKnowledge(
			@ToolParam(description = "검색 질문 또는 키워드 예: 트래블룰, 김프 계산, 외국환 한도") String query,
			@ToolParam(description = "관련 코인 심볼(선택) 예: ETH, BTC", required = false) String symbol,
			@ToolParam(description = "최대 반환 문서 수 (1~5, 기본 3)", required = false) Integer topK) {
		if (query == null || query.isBlank()) {
			return ToolResult.fail("BAD_ARGUMENT", "query 는 필수입니다.");
		}
		int limit = topK == null ? 3 : Math.max(1, Math.min(5, topK));
		String sym = symbol == null ? "" : symbol.strip().toUpperCase(Locale.ROOT);
		List<String> terms = extractTerms(query);

		List<Map<String, Object>> scored = new ArrayList<>();
		for (KnowledgeDoc doc : CORPUS) {
			if (!doc.symbols().isEmpty() && !sym.isBlank() && !doc.symbols().contains(sym)) {
				continue;
			}
			double score = score(doc, terms, query.toLowerCase(Locale.ROOT));
			if (score > 0.0) {
				Map<String, Object> row = new LinkedHashMap<>();
				row.put("id", doc.id());
				row.put("title", doc.title());
				row.put("source_type", doc.sourceType());
				row.put("source", doc.source());
				row.put("score", Math.round(score * 1000.0) / 1000.0);
				row.put("text", doc.content());
				scored.add(row);
			}
		}

		scored.sort(Comparator.comparingDouble((Map<String, Object> m) -> ((Number) m.get("score")).doubleValue()).reversed());
		List<Map<String, Object>> top = scored.size() > limit ? scored.subList(0, limit) : scored;
		if (top.isEmpty()) {
			return ToolResult.fail("NO_RESULT", "'" + query + "' 와 관련된 공식 문서·용어 근거를 찾지 못했습니다.");
		}

		for (int i = 0; i < top.size(); i++) {
			top.get(i).put("n", i + 1);
		}
		Map<String, Object> data = new LinkedHashMap<>();
		data.put("query", query);
		data.put("results", top);
		data.put("note", "문서 속 숫자·규정은 작성 시점 기준이며 현재 시세·김프는 실시간 시세 Tool 결과를 사용합니다.");
		return ToolResult.ok(data);
	}

	private static List<String> extractTerms(String query) {
		List<String> out = new ArrayList<>();
		Matcher m = TOKEN.matcher(query.toLowerCase(Locale.ROOT));
		while (m.find()) {
			String w = m.group().replaceAll("(이란|이야|이에요|예요|에서|으로|에게|까지|부터|은|는|이|가|을|를|의|도)$", "");
			if (w.length() >= 2 && !out.contains(w)) {
				out.add(w);
			}
		}
		return out;
	}

	private static double score(KnowledgeDoc doc, List<String> terms, String rawLower) {
		String hay = (doc.title() + " " + doc.content()).toLowerCase(Locale.ROOT);
		double s = 0.0;
		for (String tag : doc.tags()) {
			String tl = tag.toLowerCase(Locale.ROOT);
			if (rawLower.contains(tl)) s += 2.0;
		}
		for (String t : terms) {
			if (hay.contains(t)) s += 1.0;
		}
		return s;
	}
}
