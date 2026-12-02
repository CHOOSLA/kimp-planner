package com.ssafy.kimpplanner.ai.dto;

import java.util.Map;

/**
 * 동적 플래너 각 루프 단계의 도구 실행 이력.
 */
public record StepExecutionResult(
		int step,
		String thought,
		String tool,
		Map<String, Object> args,
		boolean ok,
		String output,
		long elapsedMs) {
}
