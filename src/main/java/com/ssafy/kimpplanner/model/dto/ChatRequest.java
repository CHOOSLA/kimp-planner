package com.ssafy.kimpplanner.model.dto;

import java.util.Map;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/**
 * 대화 요청. settings 는 화면의 '지표 설정'(RSI 기간 등)이다.
 * 값 검증은 AI 서버(Pydantic)가 한다. 여기서는 그대로 전달만 한다.
 */
public record ChatRequest(
		@NotBlank @Size(max = 1000) String message,
		@Size(max = 64) @Pattern(regexp = "[A-Za-z0-9_-]+") String sessionId,
		@Size(max = 20) Map<String, Object> settings) {
}
