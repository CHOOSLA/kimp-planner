package com.ssafy.kimpplanner.controller;

import java.util.Map;

import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.gateway.AiGatewayService;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/** 실행 로그는 로깅 Agent 가 AI 서버에 저장한다. 여기서는 목록 · 상세 · 삭제만 전달한다 (수정 API 없음, F3014) */
@RestController
@RequestMapping("/api/v1")
@RequiredArgsConstructor
@Tag(name = "logs", description = "실행 로그 조회 · 삭제, 서버 상태")
public class LogController {
	private final AiGatewayService gateway;

	@GetMapping(value = "/logs", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "실행 로그 세션 목록 조회")
	public String list() {
		return gateway.getLogs("");
	}

	@GetMapping(value = "/logs/{sessionId}", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "세션 실행 로그 상세 조회")
	public String detail(@PathVariable String sessionId) {
		return gateway.getLogs("/" + sessionId);
	}

	@GetMapping(value = "/logs/{sessionId}/verdicts", produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "세션 이상 징후 판정 조회")
	public String verdicts(@PathVariable String sessionId) {
		return gateway.getLogs("/" + sessionId + "/verdicts");
	}

	@DeleteMapping("/logs/{sessionId}")
	@Operation(summary = "세션 실행 로그 삭제")
	public ResponseEntity<Void> delete(@PathVariable String sessionId) {
		gateway.deleteLogs(sessionId);
		return ResponseEntity.noContent().build();
	}

	@GetMapping("/health")
	@Operation(summary = "서버 및 AI 게이트웨이 상태 확인 (공개)")
	public Map<String, Object> health() {
		return gateway.status();
	}
}
