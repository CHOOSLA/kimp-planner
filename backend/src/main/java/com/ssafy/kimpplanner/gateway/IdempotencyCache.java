package com.ssafy.kimpplanner.gateway;

import java.time.Duration;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.Supplier;

import org.springframework.http.HttpStatus;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.exception.ApiException;

/**
 * 중복 전송 흡수 (Idempotency-Key)
 *
 * 화면은 질문 하나마다 키 하나를 만든다. 버튼 두 번 클릭 · 네트워크 재시도로 같은 키가 다시 오면
 * - 처리 중이면 새로 실행하지 않고 먼저 시작한 실행의 결과를 함께 기다린다
 * - 끝났으면 저장해 둔 응답을 그대로 돌려준다 (LLM 을 두 번 부르지 않고, 계획도 두 번 저장되지 않는다)
 * 실패한 실행은 지워서 같은 키로 다시 시도할 수 있게 한다.
 */
@Component
public class IdempotencyCache {
	public record Result(String body, boolean replayed) {
	}

	private record Entry(CompletableFuture<String> future, long createdAt) {
	}

	private final ConcurrentHashMap<String, Entry> entries = new ConcurrentHashMap<>();
	private final Duration ttl;
	private final Duration wait;

	public IdempotencyCache(AiProperties props) {
		this.ttl = props.idempotencyTtl();
		this.wait = props.readTimeout();
	}

	public Result computeOnce(String key, Supplier<String> work) {
		Entry mine = new Entry(new CompletableFuture<>(), System.currentTimeMillis());
		Entry existing = entries.putIfAbsent(key, mine);
		if (existing != null) {
			return new Result(await(existing.future()), true);
		}
		try {
			String body = work.get();
			mine.future().complete(body);
			return new Result(body, false);
		} catch (RuntimeException e) {
			entries.remove(key, mine);
			mine.future().completeExceptionally(e);
			throw e;
		}
	}

	private String await(CompletableFuture<String> future) {
		try {
			return future.get(wait.toMillis(), TimeUnit.MILLISECONDS);
		} catch (ExecutionException e) {
			if (e.getCause() instanceof ApiException api) throw api;
			throw new ApiException(HttpStatus.BAD_GATEWAY, "AI_ERROR", "같은 요청의 앞선 처리가 실패했습니다. 다시 시도해 주세요.");
		} catch (TimeoutException e) {
			throw new ApiException(HttpStatus.GATEWAY_TIMEOUT, "AI_TIMEOUT", "응답이 늦어지고 있습니다. 잠시 후 다시 시도해 주세요.");
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			throw new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "AI_BUSY", "요청이 중단되었습니다.");
		}
	}

	@Scheduled(fixedDelay = 60_000)
	void evict() {
		long limit = System.currentTimeMillis() - ttl.toMillis();
		entries.entrySet().removeIf(e -> e.getValue().createdAt() < limit && e.getValue().future().isDone());
	}

	public int size() {
		return entries.size();
	}
}
