package com.ssafy.kimpplanner.ai.dto;

import java.util.List;

/**
 * Orchestrator-Worker 동적 플래너 최종 응답 (답변 + 단계별 실행 트레이스).
 */
public record DynamicPlanResponse(
		String engine,
		String sessionId,
		String answer,
		int loopsExecuted,
		List<StepExecutionResult> trace,
		long elapsedMs) {
}
