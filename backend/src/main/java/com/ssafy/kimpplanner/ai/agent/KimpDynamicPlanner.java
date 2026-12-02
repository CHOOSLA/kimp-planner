package com.ssafy.kimpplanner.ai.agent;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.model.ToolContext;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Service;

import com.ssafy.kimpplanner.ai.dto.DynamicPlanResponse;
import com.ssafy.kimpplanner.ai.dto.DynamicStepDecision;
import com.ssafy.kimpplanner.ai.dto.StepExecutionResult;
import com.ssafy.kimpplanner.ai.dto.ToolResult;
import com.ssafy.kimpplanner.ai.tool.KnowledgeTool;
import com.ssafy.kimpplanner.ai.tool.MarketTool;
import com.ssafy.kimpplanner.ai.tool.PlanTool;

import lombok.extern.slf4j.Slf4j;
import tools.jackson.databind.ObjectMapper;

/**
 * Orchestrator-Worker 패턴 기반 Spring AI 동적 플래너 (09_ai_proj_lab DynamicAgentPlanner 구조 이식).
 *
 * 매 루프마다 Structured Output(DynamicStepDecision)으로 다음 실행 도구와 인자를 결정하고,
 * 누적된 실행 결과(StepExecutionResult)를 근거로 재계획하거나 충분한 근거가 모이면 조기 종료한다.
 */
@Slf4j
@Service
public class KimpDynamicPlanner {

	static final int MAX_LOOPS = 5;

	private static final String DISCLAIMER = "※ 공개 시세로 계산한 참고 정보이며 투자·송금에 대한 전문가 조언을 대신하지 않습니다. "
			+ "실제 수수료, 입출금 소요 시간, 해외 거래소 상태와 외국환 관련 규정은 실행 전에 직접 확인하세요.";

	private static final String ORCHESTRATOR_SYSTEM_PROMPT = """
			너는 김프 송금 플래너의 Orchestrator-Worker 동적 계획 에이전트다.
			사용자의 요청을 해결하기 위해 허용된 도구를 단계적으로 선택하고, 이전 실행 결과를 바탕으로 다음 도구나 종료를 결정한다.

			[지침]
			1. EXECUTION_HISTORY 를 먼저 검토해 중복 호출을 피하고, 앞 단계 결과(예: 후보 코인 심볼)를 다음 도구 인자에 반영하라.
			2. 코인 추천이 필요하면 GET_PREMIUM_CANDIDATES 로 후보를 먼저 뽑은 뒤, 유력 후보의 GET_TRANSFER_STATUS 를 확인하라.
			3. 요청에 답할 근거가 충분히 모였거나 더 이상 호출할 도구가 없으면 finished=true 로 설정하라.
			4. 아직 추가 근거가 필요하면 finished=false 로 설정하고 tool, args, thought 를 채워라.
			5. 아래 허용 목록에 없는 tool 이름은 절대 쓰지 마라.

			[허용 tool 목록 및 args]
			- GET_PREMIUM_CANDIDATES (args: symbols[List<String>], limit[int], exclude[List<String>], targetDate[String])
			- GET_TRANSFER_STATUS (args: symbol[String])
			- SEARCH_EXCHANGE_NOTICES (args: symbol[String], keyword[String])
			- LIST_MY_PLANS (args: {})
			- SEARCH_MY_PLANS (args: symbol[String], direction[String], fromDate[String], toDate[String], keyword[String])
			- SEARCH_OFFICIAL_KNOWLEDGE (args: query[String], symbol[String], topK[int])
			""";

	private static final String SUMMARY_SYSTEM_PROMPT = """
			너는 김프 송금 플래너의 결과 요약 어시스턴트다.
			- 아래 EXECUTION_HISTORY 는 Spring 백엔드가 실제로 실행한 도구 결과다. 이 사실만 근거로 답하라.
			- 새로운 시세·수수료·규정을 지어내지 마라.
			- (1) 조회·검증 결과 (2) 최종 판단 및 안내 순으로 간결하게 정리하라.
			""";

	private final ChatClient plannerChatClient;
	private final MarketTool marketTool;
	private final PlanTool planTool;
	private final KnowledgeTool knowledgeTool;
	private final ObjectMapper objectMapper;

	public KimpDynamicPlanner(
			@Qualifier("kimpPlannerChatClient") ChatClient plannerChatClient,
			MarketTool marketTool,
			PlanTool planTool,
			KnowledgeTool knowledgeTool,
			ObjectMapper objectMapper) {
		this.plannerChatClient = plannerChatClient;
		this.marketTool = marketTool;
		this.planTool = planTool;
		this.knowledgeTool = knowledgeTool;
		this.objectMapper = objectMapper;
	}

	public DynamicPlanResponse run(String userMessage, String sessionId, int mno, boolean isAdmin) {
		long started = System.currentTimeMillis();
		String sid = (sessionId != null && !sessionId.isBlank())
				? sessionId.strip()
				: UUID.randomUUID().toString().replace("-", "").substring(0, 12);

		ToolContext toolContext = new ToolContext(Map.of(PlanTool.CTX_MNO, mno, PlanTool.CTX_IS_ADMIN, isAdmin));
		List<StepExecutionResult> history = new ArrayList<>();

		for (int loop = 1; loop <= MAX_LOOPS; loop++) {
			String prompt = buildPrompt(userMessage, history);
			DynamicStepDecision decision = plannerChatClient.prompt()
					.system(ORCHESTRATOR_SYSTEM_PROMPT)
					.user(prompt)
					.call()
					.entity(DynamicStepDecision.class);

			if (decision == null || decision.finished() || decision.tool() == null || decision.tool().isBlank()) {
				log.info("[KimpDynamicPlanner] loop={} finished early", loop);
				break;
			}

			Map<String, Object> args = decision.args() == null ? Collections.emptyMap() : decision.args();
			long stepStart = System.currentTimeMillis();
			ToolResult<?> result = dispatch(decision.tool().strip().toUpperCase(), args, toolContext);
			long stepElapsed = System.currentTimeMillis() - stepStart;

			history.add(new StepExecutionResult(
					loop,
					decision.thought(),
					decision.tool().strip().toUpperCase(),
					args,
					result.ok(),
					toJsonSafe(result),
					stepElapsed));
		}

		String answer = summarize(userMessage, history);
		long elapsed = System.currentTimeMillis() - started;
		return new DynamicPlanResponse("spring-ai-dynamic-planner", sid, answer, history.size(), history, elapsed);
	}

	private ToolResult<?> dispatch(String toolName, Map<String, Object> args, ToolContext toolContext) {
		return switch (toolName) {
			case "GET_PREMIUM_CANDIDATES" -> marketTool.getPremiumCandidates(
					asStringList(args.get("symbols")),
					asInt(args.get("limit")),
					asStringList(args.get("exclude")),
					asString(args.get("targetDate")));
			case "GET_TRANSFER_STATUS" -> marketTool.getTransferStatus(asString(args.get("symbol")));
			case "SEARCH_EXCHANGE_NOTICES" -> marketTool.searchExchangeNotices(
					asString(args.get("symbol")), asString(args.get("keyword")));
			case "LIST_MY_PLANS" -> planTool.listMyPlans(toolContext);
			case "SEARCH_MY_PLANS" -> planTool.searchMyPlans(
					asString(args.get("symbol")),
					asString(args.get("direction")),
					asString(args.get("fromDate")),
					asString(args.get("toDate")),
					asString(args.get("keyword")),
					toolContext);
			case "SEARCH_OFFICIAL_KNOWLEDGE" -> knowledgeTool.searchOfficialKnowledge(
					asString(args.get("query")),
					asString(args.get("symbol")),
					asInt(args.get("topK")));
			default -> ToolResult.fail("UNKNOWN_TOOL", "허용되지 않은 도구입니다: " + toolName);
		};
	}

	private String summarize(String userMessage, List<StepExecutionResult> history) {
		if (history.isEmpty()) {
			return "요청을 처리하기 위한 도구를 실행하지 않았습니다. 송금 방향·코인·날짜 등 조건을 구체적으로 알려 주세요.\n\n" + DISCLAIMER;
		}
		String content = plannerChatClient.prompt()
				.system(SUMMARY_SYSTEM_PROMPT)
				.user(buildPrompt(userMessage, history))
				.call()
				.content();
		String body = (content == null || content.isBlank()) ? "조회된 실행 결과를 요약하지 못했습니다." : content.strip();
		return body.contains("※ 공개 시세로 계산한 참고 정보") ? body : body + "\n\n" + DISCLAIMER;
	}

	private String buildPrompt(String userMessage, List<StepExecutionResult> history) {
		StringBuilder sb = new StringBuilder();
		sb.append("[USER_REQUEST]\n").append(userMessage).append("\n\n[EXECUTION_HISTORY]\n");
		if (history.isEmpty()) {
			sb.append("(아직 실행된 도구가 없습니다.)\n");
		} else {
			for (StepExecutionResult step : history) {
				sb.append(String.format("- step=%d tool=%s ok=%s args=%s thought=%s output=%s%n",
						step.step(), step.tool(), step.ok(), step.args(), step.thought(), step.output()));
			}
		}
		return sb.toString();
	}

	private String toJsonSafe(Object obj) {
		try {
			return objectMapper.writeValueAsString(obj);
		} catch (Exception e) {
			return String.valueOf(obj);
		}
	}

	private static String asString(Object v) {
		return v == null ? null : String.valueOf(v);
	}

	private static Integer asInt(Object v) {
		if (v instanceof Number n) return n.intValue();
		if (v instanceof String s && !s.isBlank()) {
			try {
				return Integer.parseInt(s.strip());
			} catch (NumberFormatException ignored) {
				return null;
			}
		}
		return null;
	}

	private static List<String> asStringList(Object v) {
		if (v instanceof List<?> list) {
			return list.stream().filter(x -> x != null).map(String::valueOf).toList();
		}
		return null;
	}
}
