package com.ssafy.kimpplanner.ai.service;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.function.Function;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.gateway.AiProperties;
import com.ssafy.kimpplanner.gateway.IdempotencyCache;

import tools.jackson.databind.ObjectMapper;

/**
 * Spring AI 실행 보호 가드 (기존 게이트웨이의 운영 보호장치 재사용).
 *
 * 1. 중복 전송 흡수(Idempotency-Key): 네트워크 재시도·더블 클릭 시 LLM 이중 과금과 계획 중복 저장을 막는다.
 * 2. 사용자·세션별 단일 실행: 같은 대화 세션에서 앞 요청이 처리 중이면 409 SESSION_BUSY 를 반환한다.
 * 3. 동시 실행 수 제한(Bulkhead): Semaphore 로 최대 동시 LLM 호출 수를 ai.max-concurrent 개로 제한하고 초과 시 503 AI_BUSY.
 */
@Component
public class SpringAiExecutionGuard {

	private final AiProperties props;
	private final IdempotencyCache idempotency;
	private final ObjectMapper objectMapper;
	private final Semaphore permits;
	private final ConcurrentHashMap<String, Long> activeSessions = new ConcurrentHashMap<>();

	public SpringAiExecutionGuard(AiProperties props, IdempotencyCache idempotency, ObjectMapper objectMapper) {
		this.props = props;
		this.idempotency = idempotency;
		this.objectMapper = objectMapper;
		this.permits = new Semaphore(props.maxConcurrent(), true);
	}

	public IdempotencyCache.Result execute(String endpoint, int mno, String sessionId, String idempotencyKey,
			Function<String, ?> work) {
		String sid = (sessionId != null && !sessionId.isBlank())
				? sessionId.strip()
				: UUID.randomUUID().toString().replace("-", "").substring(0, 12);
		String sessionKey = "u" + mno + ":" + sid;

		if (idempotencyKey == null || idempotencyKey.isBlank()) {
			return new IdempotencyCache.Result(runProtected(sessionKey, sid, work), false);
		}
		String cacheKey = "spring-ai:" + endpoint + ":" + sessionKey + ":" + idempotencyKey.strip();
		return idempotency.computeOnce(cacheKey, () -> runProtected(sessionKey, sid, work));
	}

	private String runProtected(String sessionKey, String sid, Function<String, ?> work) {
		if (activeSessions.putIfAbsent(sessionKey, System.currentTimeMillis()) != null) {
			throw new ApiException(HttpStatus.CONFLICT, "SESSION_BUSY",
					"앞 질문의 답을 만드는 중입니다. 답이 온 뒤에 다시 보내 주세요.");
		}
		try {
			if (!permits.tryAcquire(props.acquireWait().toMillis(), TimeUnit.MILLISECONDS)) {
				throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_BUSY",
						"지금 요청이 많아 잠시 뒤에 다시 시도해 주세요.");
			}
			try {
				Object result = work.apply(sid);
				return objectMapper.writeValueAsString(result);
			} finally {
				permits.release();
			}
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_BUSY", "요청이 중단되었습니다.");
		} finally {
			activeSessions.remove(sessionKey);
		}
	}

	public Map<String, Object> metrics() {
		Map<String, Object> m = new LinkedHashMap<>();
		m.put("active_sessions", activeSessions.size());
		m.put("available_permits", permits.availablePermits());
		m.put("max_concurrent", props.maxConcurrent());
		m.put("idempotency_entries", idempotency.size());
		return m;
	}
}
