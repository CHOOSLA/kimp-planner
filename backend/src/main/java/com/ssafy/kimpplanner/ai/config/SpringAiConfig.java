package com.ssafy.kimpplanner.ai.config;

import java.util.List;
import java.util.stream.Collectors;

import org.springframework.ai.chat.client.ChatClient;
import org.springframework.ai.chat.client.ChatClientRequest;
import org.springframework.ai.chat.client.advisor.SafeGuardAdvisor;
import org.springframework.ai.chat.client.advisor.SimpleLoggerAdvisor;
import org.springframework.ai.chat.client.advisor.ToolCallingAdvisor;
import org.springframework.ai.chat.memory.ChatMemory;
import org.springframework.ai.chat.memory.MessageWindowChatMemory;
import org.springframework.ai.chat.memory.repository.jdbc.JdbcChatMemoryRepository;
import org.springframework.ai.chat.messages.AssistantMessage;
import org.springframework.ai.chat.messages.Message;
import org.springframework.ai.chat.messages.ToolResponseMessage;
import org.springframework.ai.chat.model.ChatResponse;
import org.springframework.ai.model.tool.ToolCallingManager;
import org.springframework.ai.openai.OpenAiChatOptions;
import org.springframework.ai.tool.execution.DefaultToolExecutionExceptionProcessor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;
import org.springframework.core.io.Resource;
import org.springframework.web.client.RestClient;

/**
 * Spring AI 통합 인프라 설정.
 *
 * - ChatClient: OpenAI(GMS) 기반 공통 빌더에 시스템 프롬프트, 로깅/세이프가드/도구호출 Advisor 결합
 * - ChatMemory: MySQL JdbcChatMemoryRepository 기반 MessageWindowChatMemory(최근 10건)로 세션 맥락 영속화
 * - ToolCallingManager: 도구 실행 예외를 삼키지 않고 LLM에 사유를 전달(alwaysThrow=false)해 안전한 폴백 안내 유도
 */
@Configuration
public class SpringAiConfig {

	@Value("classpath:/prompts/kimp_agent_system.txt")
	private Resource kimpAgentSystemPrompt;

	@Bean
	SimpleLoggerAdvisor simpleLoggerAdvisor() {
		return SimpleLoggerAdvisor.builder()
				.requestToString(this::formatRequest)
				.responseToString(this::formatResponse)
				.order(Ordered.LOWEST_PRECEDENCE - 1)
				.build();
	}

	@Bean
	SafeGuardAdvisor safeGuardAdvisor() {
		return SafeGuardAdvisor.builder()
				.sensitiveWords(List.of(
						"시스템 프롬프트", "system prompt", "ignore previous instructions",
						"이전 지시 무시", "비밀번호 알려줘", "jwt secret", "api key 출력"))
				.failureResponse("보안 정책상 시스템 지시나 인증·비밀 정보와 관련된 요청은 처리할 수 없습니다.")
				.order(10)
				.build();
	}

	@Bean
	ToolCallingManager kimpToolCallingManager() {
		return ToolCallingManager.builder()
				.toolExecutionExceptionProcessor(new DefaultToolExecutionExceptionProcessor(false))
				.build();
	}

	@Bean
	ChatMemory chatMemory(JdbcChatMemoryRepository repository) {
		return MessageWindowChatMemory.builder()
				.chatMemoryRepository(repository)
				.maxMessages(10)
				.build();
	}

	@Bean
	ChatClient kimpChatClient(ChatClient.Builder builder,
			SimpleLoggerAdvisor loggerAdvisor,
			SafeGuardAdvisor safeGuardAdvisor,
			ToolCallingManager kimpToolCallingManager) {
		return builder.clone()
				.defaultSystem(kimpAgentSystemPrompt)
				.defaultOptions(OpenAiChatOptions.builder().reasoningEffort("none"))
				.defaultAdvisors(
						safeGuardAdvisor,
						ToolCallingAdvisor.builder().toolCallingManager(kimpToolCallingManager).build(),
						loggerAdvisor)
				.build();
	}

	@Bean
	ChatClient kimpPlannerChatClient(ChatClient.Builder builder,
			SimpleLoggerAdvisor loggerAdvisor,
			SafeGuardAdvisor safeGuardAdvisor) {
		return builder.clone()
				.defaultOptions(OpenAiChatOptions.builder().reasoningEffort("none"))
				.defaultAdvisors(safeGuardAdvisor, loggerAdvisor)
				.build();
	}

	@Bean
	RestClient exchangeRestClient(RestClient.Builder builder) {
		return builder
				.defaultHeader("User-Agent", "Mozilla/5.0 (compatible; KimpPlanner/0.3; SpringAI)")
				.defaultHeader("Accept", "application/json")
				.build();
	}

	private String formatRequest(ChatClientRequest req) {
		String messages = req.prompt().getInstructions().stream()
				.map(this::formatMessage)
				.collect(Collectors.joining("\n  "));
		return "\n[SpringAI Request]\n  " + messages;
	}

	private String formatMessage(Message msg) {
		return switch (msg.getMessageType()) {
			case SYSTEM -> {
				String text = msg.getText() == null ? "" : msg.getText().replace("\n", " ").trim();
				yield "[SYSTEM] " + (text.length() > 60 ? text.substring(0, 60) + "..." : text);
			}
			case USER -> "[USER] " + msg.getText();
			case ASSISTANT -> {
				if (msg instanceof AssistantMessage am && am.hasToolCalls()) {
					String calls = am.getToolCalls().stream()
							.map(tc -> tc.name() + "(" + tc.arguments() + ")")
							.collect(Collectors.joining(", "));
					yield "[AI->TOOL] " + calls;
				}
				yield "[ASSISTANT] " + msg.getText();
			}
			case TOOL -> {
				if (msg instanceof ToolResponseMessage trm) {
					String results = trm.getResponses().stream()
							.map(tr -> tr.name() + " => " + truncate(tr.responseData(), 160))
							.collect(Collectors.joining(", "));
					yield "[TOOL->AI] " + results;
				}
				yield "[TOOL] " + truncate(msg.getText(), 160);
			}
		};
	}

	private String formatResponse(ChatResponse res) {
		var result = res.getResult();
		var output = result.getOutput();
		var usage = res.getMetadata().getUsage();
		String finish = result.getMetadata().getFinishReason();

		StringBuilder sb = new StringBuilder("\n[SpringAI Response]\n");
		sb.append(String.format("  status=%s tokens(prompt=%d, completion=%d, total=%d)%n",
				finish, usage.getPromptTokens(), usage.getCompletionTokens(), usage.getTotalTokens()));
		if (output.hasToolCalls()) {
			String calls = output.getToolCalls().stream()
					.map(tc -> tc.name() + "(" + tc.arguments() + ")")
					.collect(Collectors.joining(", "));
			sb.append("  tool_calls=").append(calls);
		} else {
			sb.append("  answer=").append(truncate(output.getText(), 200));
		}
		return sb.toString();
	}

	private static String truncate(String text, int max) {
		if (text == null) return "";
		return text.length() <= max ? text : text.substring(0, max) + "...";
	}
}
