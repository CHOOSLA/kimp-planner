package com.ssafy.kimpplanner.ai.dto;

import java.util.Map;

/**
 * Orchestrator-Worker 동적 플래너의 단계별 의사결정 Structured Output.
 *
 * 자유 텍스트 파싱 대신 Spring AI entity(DynamicStepDecision.class)로 JSON 스키마를 강제해
 * 도구 선택 오류와 인자 누락을 구조적으로 차단한다.
 */
public record DynamicStepDecision(
		boolean finished,
		String thought,
		String tool,
		Map<String, Object> args) {
}
