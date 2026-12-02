package com.ssafy.kimpplanner.ai.dto;

/**
 * Spring AI Tool Agent 대화 응답 DTO.
 */
public record AiChatResponse(
		String engine,
		String sessionId,
		String conversationId,
		String answer,
		long elapsedMs) {
}
