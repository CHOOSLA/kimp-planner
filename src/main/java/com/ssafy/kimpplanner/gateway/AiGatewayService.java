package com.ssafy.kimpplanner.gateway;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

import com.ssafy.kimpplanner.exception.ApiException;

/**
 * AI 서버(FastAPI) 게이트웨이
 *
 * 1. 세션별 단일 실행 — 한 대화에서 앞 질문이 끝나기 전에 다음 질문이 오면 409.
 * 2. 동시 실행 수 제한(bulkhead) — AI 서버로 동시에 보내는 대화는 ai.max-concurrent 개까지.
 * 3. 중복 전송 흡수 — IdempotencyCache 참고.
 * 4. 인증 토큰 전달 — FastAPI 가 Spring /api/v1/plans 를 되부를 때 같은 사용자 권한으로 동작하도록 Authorization 헤더를 전달한다.
 * 5. 실패 번역 — AI 서버가 꺼져 있거나 늦으면 내부 상세 대신 안내 문장과 코드를 준다 (NF3002 · NF3003).
 */
@Service
public class AiGatewayService {
	private static final Logger log = LoggerFactory.getLogger(AiGatewayService.class);

	private final RestClient ai;
	private final AiProperties props;
	private final Semaphore permits;
	private final ConcurrentHashMap<String, Long> activeSessions = new ConcurrentHashMap<>();
	private final IdempotencyCache idempotency;

	public AiGatewayService(RestClient aiRestClient, AiProperties props, IdempotencyCache idempotency) {
		this.ai = aiRestClient;
		this.props = props;
		this.permits = new Semaphore(props.maxConcurrent(), true);
		this.idempotency = idempotency;
	}

	public IdempotencyCache.Result chat(String message, String sessionId, Map<String, Object> settings,
			String idempotencyKey, String authorization) {
		String sid = sessionId != null && !sessionId.isBlank() ? sessionId
				: UUID.randomUUID().toString().replace("-", "").substring(0, 12);
		if (idempotencyKey == null || idempotencyKey.isBlank()) {
			return new IdempotencyCache.Result(runChat(sid, message, settings, authorization), false);
		}
		return idempotency.computeOnce(sid + ":" + idempotencyKey, () -> runChat(sid, message, settings, authorization));
	}

	/** 시세 표 · 차트 (공개 읽기 전용). AI 서버의 응답을 그대로 전달한다 */
	public String market(String pathAndQuery) {
		return call(() -> ai.get().uri("/api/market" + pathAndQuery).retrieve().body(String.class));
	}

	private String runChat(String sid, String message, Map<String, Object> settings, String authorization) {
		if (activeSessions.putIfAbsent(sid, System.currentTimeMillis()) != null) {
			throw new ApiException(HttpStatus.CONFLICT, "SESSION_BUSY", "앞 질문의 답을 만드는 중입니다. 답이 온 뒤에 다시 보내 주세요.");
		}
		try {
			if (!permits.tryAcquire(props.acquireWait().toMillis(), TimeUnit.MILLISECONDS)) {
				throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_BUSY", "지금 요청이 많아 잠시 뒤에 다시 시도해 주세요.");
			}
			try {
				Map<String, Object> body = new LinkedHashMap<>();
				body.put("message", message);
				body.put("session_id", sid);
				if (settings != null && !settings.isEmpty()) body.put("settings", settings);
				return call(() -> {
					var req = ai.post().uri("/api/chat").contentType(MediaType.APPLICATION_JSON);
					if (authorization != null && !authorization.isBlank()) {
						req = req.header(HttpHeaders.AUTHORIZATION, authorization);
					}
					return req.body(body).retrieve().body(String.class);
				});
			} finally {
				permits.release();
			}
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_BUSY", "요청이 중단되었습니다.");
		} finally {
			activeSessions.remove(sid);
		}
	}

	/** 실행 로그 조회 · 삭제는 AI 서버(로깅 Agent 저장소)에 그대로 전달한다. 수정 API 는 없다 */
	public String getLogs(String path) {
		return call(() -> ai.get().uri("/api/logs" + path).retrieve().body(String.class));
	}

	/** 캘린더 Tool (F3023). AI 서버의 ok/fail 응답을 그대로 전달한다 */
	public String calendarBusy(String date) {
		return call(() -> ai.get().uri(u -> u.path("/api/calendar/busy").queryParam("date", date).build())
				.retrieve().body(String.class));
	}

	public String calendarRegister(long planId, String authorization) {
		return call(() -> {
			var req = ai.post().uri("/api/calendar/events").contentType(MediaType.APPLICATION_JSON);
			if (authorization != null && !authorization.isBlank()) {
				req = req.header(HttpHeaders.AUTHORIZATION, authorization);
			}
			return req.body(Map.of("plan_id", planId)).retrieve().body(String.class);
		});
	}

	public void deleteLogs(String sessionId) {
		call(() -> {
			ai.delete().uri("/api/logs/{sid}", sessionId).retrieve().toBodilessEntity();
			return "";
		});
	}

	public Map<String, Object> status() {
		Map<String, Object> s = new LinkedHashMap<>();
		s.put("active_sessions", activeSessions.size());
		s.put("available_permits", permits.availablePermits());
		s.put("max_concurrent", props.maxConcurrent());
		s.put("idempotency_entries", idempotency.size());
		try {
			s.put("ai", ai.get().uri("/api/health").retrieve().body(Map.class));
		} catch (Exception e) {
			s.put("ai", Map.of("status", "down"));
		}
		return s;
	}

	private String call(java.util.function.Supplier<String> request) {
		try {
			return request.get();
		} catch (ResourceAccessException e) {
			log.warn("AI 서버 연결 실패: {}", e.getMessage());
			throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_UNAVAILABLE",
					"AI 서버에 연결하지 못했습니다. AI 서버(FastAPI, 8000)가 켜져 있는지 확인해 주세요.");
		} catch (RestClientResponseException e) {
			int status = e.getStatusCode().value();
			log.warn("AI 서버 오류 응답: {}", status);
			if (status == 401) throw new ApiException(HttpStatus.UNAUTHORIZED, "TOKEN_ERROR", "인증이 만료되었습니다. 다시 로그인해 주세요.");
			if (status == 403) throw new ApiException(HttpStatus.FORBIDDEN, "FORBIDDEN", "권한이 없습니다.");
			if (status == 404) throw new ApiException(HttpStatus.NOT_FOUND, "NOT_FOUND", "대상을 찾지 못했습니다.");
			if (status == 409) throw new ApiException(HttpStatus.CONFLICT, "SESSION_BUSY", "앞 질문의 답을 만드는 중입니다.");
			if (status == 422) throw new ApiException(HttpStatus.BAD_REQUEST, "BAD_REQUEST", "요청 형식이 올바르지 않습니다.");
			throw new ApiException(HttpStatus.BAD_GATEWAY, "AI_ERROR", "AI 서버가 요청을 처리하지 못했습니다.");
		}
	}
}
