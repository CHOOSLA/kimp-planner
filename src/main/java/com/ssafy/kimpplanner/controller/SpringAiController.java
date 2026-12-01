package com.ssafy.kimpplanner.controller;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.ai.agent.KimpDynamicPlanner;
import com.ssafy.kimpplanner.ai.agent.KimpToolAgent;
import com.ssafy.kimpplanner.ai.service.SpringAiExecutionGuard;
import com.ssafy.kimpplanner.gateway.IdempotencyCache;
import com.ssafy.kimpplanner.model.dto.ChatRequest;
import com.ssafy.kimpplanner.security.dto.CustomUserDetails;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/**
 * Spring AI 통합 에이전트 API (기존 FastAPI 게이트웨이 /api/v1/chat 과 병행 운영).
 *
 * - 기존 /api/v1/chat 은 FastAPI+LangGraph 호환용으로 유지한다.
 * - /api/v1/ai/** 는 Spring Security 인증 주체(CustomUserDetails)를 ToolContext 로 직접 전달하고,
 *   MyBatis/MySQL PlanService 및 JDBC ChatMemory 를 단일 Spring 프로세스 안에서 결합한다.
 */
@RestController
@RequestMapping("/api/v1/ai")
@RequiredArgsConstructor
@Tag(name = "spring-ai", description = "Spring AI 통합 에이전트 (Tool Calling · JDBC ChatMemory · Orchestrator-Worker, JWT 인증 필요)")
public class SpringAiController {

	private final KimpToolAgent toolAgent;
	private final KimpDynamicPlanner dynamicPlanner;
	private final SpringAiExecutionGuard executionGuard;

	@Value("${spring.ai.openai.chat.options.model:gpt-6-luna}")
	private String chatModel;

	@Value("${spring.ai.openai.api-key:not-configured}")
	private String apiKey;

	@PostMapping(value = "/chat", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "Spring AI Tool Agent 대화",
			description = "Spring AI ChatClient + JDBC ChatMemory + @Tool(시세·입출금·내 송금 계획·공식 규정)로 응답한다. "
					+ "사용자 인증 정보(mno)는 ToolContext 로만 전달되며, Idempotency-Key · 세션 단일 실행(409) · Bulkhead(503)가 적용된다.")
	public ResponseEntity<String> chat(
			@AuthenticationPrincipal CustomUserDetails user,
			@Validated @RequestBody ChatRequest req,
			@RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey) {
		IdempotencyCache.Result result = executionGuard.execute("chat", user.getMno(), req.sessionId(), idempotencyKey,
				sid -> toolAgent.chat(req.message(), sid, user.getMno(), user.isAdmin()));
		return ResponseEntity.ok()
				.contentType(MediaType.APPLICATION_JSON)
				.header("Idempotent-Replay", String.valueOf(result.replayed()))
				.body(result.body());
	}

	@PostMapping(value = "/plan-agent", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "Spring AI Orchestrator-Worker 동적 플래너",
			description = "Structured Output(DynamicStepDecision)으로 최대 5단계까지 도구를 동적 선택·실행하고 실행 트레이스와 최종 요약을 반환한다. "
					+ "Idempotency-Key · 세션 단일 실행(409) · Bulkhead(503)가 적용된다.")
	public ResponseEntity<String> planAgent(
			@AuthenticationPrincipal CustomUserDetails user,
			@Validated @RequestBody ChatRequest req,
			@RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey) {
		IdempotencyCache.Result result = executionGuard.execute("plan-agent", user.getMno(), req.sessionId(), idempotencyKey,
				sid -> dynamicPlanner.run(req.message(), sid, user.getMno(), user.isAdmin()));
		return ResponseEntity.ok()
				.contentType(MediaType.APPLICATION_JSON)
				.header("Idempotent-Replay", String.valueOf(result.replayed()))
				.body(result.body());
	}

	@GetMapping("/status")
	@Operation(summary = "Spring AI 통합 엔진 상태 (공개)",
			description = "Spring AI 통합 엔진 구성, 등록된 @Tool 목록, 실행 가드 현황, FastAPI 게이트웨이 병행 상태를 반환한다.")
	public Map<String, Object> status() {
		Map<String, Object> body = new LinkedHashMap<>();
		body.put("mode", "parallel_migration");
		body.put("legacy_gateway_endpoint", "/api/v1/chat");
		body.put("spring_ai_endpoints", List.of("/api/v1/ai/chat", "/api/v1/ai/plan-agent"));
		body.put("chat_model", chatModel);
		body.put("api_key_configured", apiKey != null && !apiKey.isBlank() && !"not-configured".equals(apiKey));
		body.put("chat_memory", "MessageWindowChatMemory(JdbcChatMemoryRepository, maxMessages=10)");
		body.put("advisors", List.of("SafeGuardAdvisor", "ToolCallingAdvisor", "MessageChatMemoryAdvisor", "SimpleLoggerAdvisor"));
		body.put("guard", executionGuard.metrics());
		body.put("tools", List.of(
				"MarketTool.getPremiumCandidates",
				"MarketTool.getTransferStatus",
				"MarketTool.searchExchangeNotices",
				"PlanTool.listMyPlans",
				"PlanTool.searchMyPlans",
				"PlanTool.createTransferPlan",
				"KnowledgeTool.searchOfficialKnowledge"));
		return body;
	}
}
