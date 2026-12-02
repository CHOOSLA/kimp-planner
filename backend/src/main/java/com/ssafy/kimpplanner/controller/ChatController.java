package com.ssafy.kimpplanner.controller;

import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.gateway.AiGatewayService;
import com.ssafy.kimpplanner.gateway.IdempotencyCache;
import com.ssafy.kimpplanner.model.dto.ChatRequest;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

@RestController
@RequestMapping("/api/v1/chat")
@RequiredArgsConstructor
@Tag(name = "chat", description = "대화 요청 → AI 서버(Agent) 실행 (JWT 인증 필요)")
public class ChatController {
	private final AiGatewayService gateway;

	@PostMapping(produces = MediaType.APPLICATION_JSON_VALUE)
	@Operation(summary = "대화", description = "Idempotency-Key 를 보내면 같은 키의 재전송은 한 번만 실행된다. "
			+ "같은 세션의 이전 요청이 처리 중이면 409, AI 서버가 붐비면 503")
	public ResponseEntity<String> chat(@Validated @RequestBody ChatRequest req,
			@RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
			@RequestHeader(value = HttpHeaders.AUTHORIZATION, required = false) String authorization) {
		IdempotencyCache.Result result = gateway.chat(
				req.message(), req.sessionId(), req.settings(), idempotencyKey, authorization);
		return ResponseEntity.ok().contentType(MediaType.APPLICATION_JSON)
				.header("Idempotent-Replay", String.valueOf(result.replayed())).body(result.body());
	}
}
