package com.ssafy.kimpplanner.model.dto;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** 계획 저장 · 수정 요청. 수정할 때는 읽어 온 version 을 함께 보낸다 (다르면 409) */
public record PlanRequest(
		@NotBlank @Size(max = 100) String title,
		@NotBlank @Size(max = 20) String symbol,
		@NotNull @Pattern(regexp = "to_foreign|to_domestic") String direction,
		@Min(0) Long amountKrw,
		@NotNull @Pattern(regexp = "\\d{4}-\\d{2}-\\d{2}", message = "YYYY-MM-DD 형식이어야 합니다") String planDate,
		@NotNull @Pattern(regexp = "([01]\\d|2[0-3]):[0-5]\\d", message = "HH:MM 형식이어야 합니다") String startTime,
		@NotNull @Pattern(regexp = "([01]\\d|2[0-3]):[0-5]\\d", message = "HH:MM 형식이어야 합니다") String endTime,
		Double premiumPct,
		@Size(max = 500) String memo,
		Integer version) {
}
