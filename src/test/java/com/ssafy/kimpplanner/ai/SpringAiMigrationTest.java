package com.ssafy.kimpplanner.ai;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.model.ToolContext;

import com.ssafy.kimpplanner.ai.agent.KimpDynamicPlanner;
import com.ssafy.kimpplanner.ai.dto.DynamicPlanResponse;
import com.ssafy.kimpplanner.ai.dto.DynamicStepDecision;
import com.ssafy.kimpplanner.ai.dto.ToolResult;
import com.ssafy.kimpplanner.ai.tool.KnowledgeTool;
import com.ssafy.kimpplanner.ai.tool.MarketTool;
import com.ssafy.kimpplanner.ai.tool.PlanTool;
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
}
