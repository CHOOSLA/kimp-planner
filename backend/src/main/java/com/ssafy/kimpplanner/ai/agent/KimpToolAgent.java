package com.ssafy.kimpplanner.ai.agent;

import java.util.Map;
import java.util.UUID;

import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.advisor.MessageChatMemoryAdvisor;
import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Service;

import com.ssafy.kimpplanner.ai.dto.AiChatResponse;
import com.ssafy.kimpplanner.ai.tool.KnowledgeTool;
import com.ssafy.kimpplanner.ai.tool.MarketTool;
import com.ssafy.kimpplanner.ai.tool.PlanTool;

import lombok.extern.slf4j.Slf4j;

/**
 * Spring AI Tool Calling + JDBC ChatMemory 기반 대화 에이전트.
 *
 * - conversationId 를 "u{mno}:{sessionId}" 로 네임스페이스 격리해 타 사용자 세션 충돌을 차단한다.
 * - 인증된 사용자 식별자(mno, isAdmin)는 프롬프트가 아닌 ToolContext 로만 전달해
 *   LLM 프롬프트 인젝션으로 타인의 송금 계획에 접근하는 경로를 원천 차단한다.
 */
@Slf4j
@Service
public class KimpToolAgent {

	private final ChatClient chatClient;
	private final ChatMemory chatMemory;
	private final MarketTool marketTool;
	private final PlanTool planTool;
	private final KnowledgeTool knowledgeTool;

	public KimpToolAgent(
			@Qualifier("kimpChatClient") ChatClient chatClient,
			ChatMemory chatMemory,
			MarketTool marketTool,
			PlanTool planTool,
			KnowledgeTool knowledgeTool) {
		this.chatClient = chatClient;
		this.chatMemory = chatMemory;
		this.marketTool = marketTool;
		this.planTool = planTool;
		this.knowledgeTool = knowledgeTool;
	}

	public AiChatResponse chat(String userMessage, String sessionId, int mno, boolean isAdmin) {
		long started = System.currentTimeMillis();
		String sid = (sessionId != null && !sessionId.isBlank())
				? sessionId.strip()
				: UUID.randomUUID().toString().replace("-", "").substring(0, 12);
		String conversationId = "u" + mno + ":" + sid;

		log.info("[KimpToolAgent] start conversationId={} mno={}", conversationId, mno);

		String answer = chatClient.prompt()
				.advisors(MessageChatMemoryAdvisor.builder(chatMemory).build())
				.advisors(spec -> spec.param(ChatMemory.CONVERSATION_ID, conversationId))
				.user(userMessage)
				.tools(marketTool, planTool, knowledgeTool)
				.toolContext(Map.of(PlanTool.CTX_MNO, mno, PlanTool.CTX_IS_ADMIN, isAdmin))
				.call()
				.content();

		long elapsed = System.currentTimeMillis() - started;
		return new AiChatResponse("spring-ai-tool-agent", sid, conversationId,
				answer == null ? "" : answer, elapsed);
	}
}
