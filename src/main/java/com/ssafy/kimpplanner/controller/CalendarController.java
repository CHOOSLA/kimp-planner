package com.ssafy.kimpplanner.controller;

import java.util.Map;

import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.gateway.AiGatewayService;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/** 캘린더 (심화 F3023). 일정은 AI 서버의 캘린더 Tool 이 다룬다. 응답은 Tool 과 같은 ok/fail 모양 */
@RestController
@RequestMapping("/api/v1/calendar")
@RequiredArgsConstructor
@Tag(name = "calendar", description = "일정 조회 · 계획을 캘린더에 등록 (JWT 인증 필요)")
public class CalendarController {
	private final AiGatewayService gateway;

	@GetMapping(value = "/busy", produces = MediaType.APPLICATION_JSON_VALUE)
	public String busy(@RequestParam String date) {
		return gateway.calendarBusy(date);
	}

	@PostMapping(value = "/events", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "계획을 캘린더에 등록", description = "plan_id 하나만 받는다. 같은 계획을 여러 번 등록해도 일정은 하나")
	public String register(
			@RequestBody Map<String, Long> body,
			@RequestHeader(value = HttpHeaders.AUTHORIZATION, required = false) String authorization) {
		Long planId = body.get("plan_id");
		if (planId == null || planId <= 0) {
			throw new ApiException(HttpStatus.BAD_REQUEST, "BAD_REQUEST", "plan_id 는 양의 정수입니다.");
		}
		return gateway.calendarRegister(planId, authorization);
	}
}
