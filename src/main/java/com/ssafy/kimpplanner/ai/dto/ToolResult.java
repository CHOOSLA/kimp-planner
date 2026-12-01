package com.ssafy.kimpplanner.ai.dto;

import java.util.Map;

/**
 * Spring AI Tool 공통 응답 규격.
 *
 * Python FastAPI 서버(tool_base.py)의 ok/fail 일관 응답 철학을 그대로 이식해
 * 외부 API 장애나 입력 오류 시 예외로 대화가 끊어지지 않고 LLM이 사유를 근거로 판단하도록 한다.
 */
public record ToolResult<T>(boolean ok, T data, ErrorDetail error) {

	public record ErrorDetail(String code, String message) {
	}

	public static <T> ToolResult<T> ok(T data) {
		return new ToolResult<>(true, data, null);
	}

	public static <T> ToolResult<T> fail(String code, String message) {
		return new ToolResult<>(false, null, new ErrorDetail(code, message));
	}

	public static ToolResult<Map<String, Object>> okMap(Map<String, Object> data) {
		return ok(data);
	}
}
