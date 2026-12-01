package com.ssafy.kimpplanner.ai;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.model.ToolContext;
import org.springframework.http.HttpStatus;

import com.ssafy.kimpplanner.ai.agent.KimpDynamicPlanner;
import com.ssafy.kimpplanner.ai.dto.DynamicPlanResponse;
import com.ssafy.kimpplanner.ai.dto.DynamicStepDecision;
import com.ssafy.kimpplanner.ai.dto.ToolResult;
import com.ssafy.kimpplanner.ai.service.SpringAiExecutionGuard;
import com.ssafy.kimpplanner.ai.tool.KnowledgeTool;
import com.ssafy.kimpplanner.ai.tool.MarketTool;
import com.ssafy.kimpplanner.ai.tool.PlanTool;
import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.gateway.AiProperties;
import com.ssafy.kimpplanner.gateway.IdempotencyCache;
import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanRequest;
import com.ssafy.kimpplanner.model.dto.PlanSaveResult;
import com.ssafy.kimpplanner.model.service.PlanService;

import tools.jackson.databind.ObjectMapper;

class SpringAiMigrationTest {

	@Test
	void planToolBlocksAccessWhenToolContextMissingMno() {
		PlanService planService = mock(PlanService.class);
		PlanTool planTool = new PlanTool(planService);

		ToolResult<Map<String, Object>> result = planTool.listMyPlans(new ToolContext(Map.of()));
		assertThat(result.ok()).isFalse();
		assertThat(result.error().code()).isEqualTo("UNAUTHORIZED");
	}

	@Test
	void planToolDelegatesDirectlyToPlanServiceWithAuthenticatedMno() {
		PlanService planService = mock(PlanService.class);
		Plan sample = new Plan();
		sample.setId(42L);
		sample.setMno(7);
		sample.setTitle("XRP 송금");
		sample.setSymbol("XRP");
		when(planService.listByMember(7)).thenReturn(List.of(sample));

		PlanTool planTool = new PlanTool(planService);
		ToolContext ctx = new ToolContext(Map.of(PlanTool.CTX_MNO, 7, PlanTool.CTX_IS_ADMIN, false));

		ToolResult<Map<String, Object>> listed = planTool.listMyPlans(ctx);
		assertThat(listed.ok()).isTrue();
		assertThat(listed.data().get("count")).isEqualTo(1);
		verify(planService).listByMember(7);

		PlanSaveResult saveResult = new PlanSaveResult(sample, List.of());
		when(planService.create(eq(7), any(PlanRequest.class))).thenReturn(saveResult);

		ToolResult<PlanSaveResult> created = planTool.createTransferPlan(
				"XRP 송금", "xrp", "to_foreign", 3_000_000L, "2026-12-10", "14:00", "16:00", 1.1, "테스트", ctx);
		assertThat(created.ok()).isTrue();
		assertThat(created.data().plan().getId()).isEqualTo(42L);
	}

	@Test
	void knowledgeToolReturnsRelevantOfficialDocsAndMarksNonRealtimeNote() {
		KnowledgeTool tool = new KnowledgeTool();

		ToolResult<Map<String, Object>> res = tool.searchOfficialKnowledge("트래블룰 해외송금 규정이 뭐야?", null, 2);
		assertThat(res.ok()).isTrue();
		@SuppressWarnings("unchecked")
		List<Map<String, Object>> results = (List<Map<String, Object>>) res.data().get("results");
		assertThat(results).isNotEmpty();
		assertThat(results.get(0).get("id")).isEqualTo("travel-rule");
		assertThat(String.valueOf(res.data().get("note"))).contains("작성 시점 기준");
	}

	@Test
	void dynamicPlannerExecutesMultiStepLoopAndStopsOnFinishedDecision() {
		ChatClient chatClient = mock(ChatClient.class);
		ChatClient.ChatClientRequestSpec reqSpec = mock(ChatClient.ChatClientRequestSpec.class);
		ChatClient.CallResponseSpec callSpec = mock(ChatClient.CallResponseSpec.class);

		when(chatClient.prompt()).thenReturn(reqSpec);
		when(reqSpec.system(anyString())).thenReturn(reqSpec);
		when(reqSpec.user(anyString())).thenReturn(reqSpec);
		when(reqSpec.call()).thenReturn(callSpec);

		when(callSpec.entity(DynamicStepDecision.class))
				.thenReturn(new DynamicStepDecision(false, "트래블룰 규정 먼저 확인", "SEARCH_OFFICIAL_KNOWLEDGE",
						Map.of("query", "트래블룰")))
				.thenReturn(new DynamicStepDecision(true, "충분한 근거 수집 완료", null, Map.of()));
		when(callSpec.content()).thenReturn("(1) 조회 결과: 트래블룰 확인 완료\n(2) 최종 안내: 화이트리스트 등록 필요");

		MarketTool marketTool = mock(MarketTool.class);
		PlanTool planTool = mock(PlanTool.class);
		KnowledgeTool knowledgeTool = new KnowledgeTool();

		KimpDynamicPlanner planner = new KimpDynamicPlanner(
				chatClient, marketTool, planTool, knowledgeTool, new ObjectMapper());

		DynamicPlanResponse response = planner.run("트래블룰 알려줘", "sess-1", 7, false);

		assertThat(response.engine()).isEqualTo("spring-ai-dynamic-planner");
		assertThat(response.loopsExecuted()).isEqualTo(1);
		assertThat(response.trace()).hasSize(1);
		assertThat(response.trace().get(0).tool()).isEqualTo("SEARCH_OFFICIAL_KNOWLEDGE");
		assertThat(response.trace().get(0).ok()).isTrue();
		assertThat(response.answer()).contains("화이트리스트 등록 필요");
		assertThat(response.answer()).contains("공개 시세로 계산한 참고 정보");
	}

	@Test
	void executionGuardReplaysIdempotentRequestOnce() {
		AiProperties props = new AiProperties("http://localhost:8000", Duration.ofSeconds(1), Duration.ofSeconds(5),
				2, Duration.ofMillis(100), Duration.ofMinutes(5));
		IdempotencyCache cache = new IdempotencyCache(props);
		SpringAiExecutionGuard guard = new SpringAiExecutionGuard(props, cache, new ObjectMapper());

		AtomicInteger calls = new AtomicInteger();
		IdempotencyCache.Result first = guard.execute("chat", 7, "s1", "req-key-1",
				sid -> Map.of("count", calls.incrementAndGet(), "sid", sid));
		IdempotencyCache.Result second = guard.execute("chat", 7, "s1", "req-key-1",
				sid -> Map.of("count", calls.incrementAndGet(), "sid", sid));

		assertThat(calls.get()).isEqualTo(1);
		assertThat(first.replayed()).isFalse();
		assertThat(second.replayed()).isTrue();
		assertThat(second.body()).isEqualTo(first.body());
	}

	@Test
	void executionGuardEnforcesSessionBusyAndBulkheadLimit() throws Exception {
		AiProperties props = new AiProperties("http://localhost:8000", Duration.ofSeconds(1), Duration.ofSeconds(5),
				1, Duration.ofMillis(80), Duration.ofMinutes(5));
		SpringAiExecutionGuard guard = new SpringAiExecutionGuard(props, new IdempotencyCache(props), new ObjectMapper());

		CountDownLatch entered = new CountDownLatch(1);
		CountDownLatch release = new CountDownLatch(1);

		ExecutorService pool = Executors.newSingleThreadExecutor();
		try {
			Future<IdempotencyCache.Result> running = pool.submit(() -> guard.execute("chat", 7, "same-sess", null, sid -> {
				entered.countDown();
				try {
					release.await(3, TimeUnit.SECONDS);
				} catch (InterruptedException e) {
					Thread.currentThread().interrupt();
				}
				return Map.of("ok", true);
			}));

			assertThat(entered.await(2, TimeUnit.SECONDS)).isTrue();

			// 같은 사용자·세션 동시 요청 -> 409 SESSION_BUSY
			assertThatThrownBy(() -> guard.execute("chat", 7, "same-sess", null, sid -> Map.of("ok", true)))
					.isInstanceOf(ApiException.class)
					.satisfies(ex -> {
						ApiException api = (ApiException) ex;
						assertThat(api.getStatus()).isEqualTo(HttpStatus.CONFLICT);
						assertThat(api.getCode()).isEqualTo("SESSION_BUSY");
					});

			// 다른 세션이라도 maxConcurrent=1 초과 -> 503 AI_BUSY
			assertThatThrownBy(() -> guard.execute("chat", 8, "other-sess", null, sid -> Map.of("ok", true)))
					.isInstanceOf(ApiException.class)
					.satisfies(ex -> {
						ApiException api = (ApiException) ex;
						assertThat(api.getStatus()).isEqualTo(HttpStatus.SERVICE_UNAVAILABLE);
						assertThat(api.getCode()).isEqualTo("AI_BUSY");
					});

			release.countDown();
			assertThat(running.get(2, TimeUnit.SECONDS).body()).contains("\"ok\":true");
		} finally {
			pool.shutdownNow();
		}
	}
}
