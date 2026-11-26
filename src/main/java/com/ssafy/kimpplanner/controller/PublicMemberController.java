package com.ssafy.kimpplanner.controller;

import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.dto.MemberSignupRequest;
import com.ssafy.kimpplanner.model.service.MemberService;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.responses.ApiResponses;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/** 공개 회원 API (회원가입 · 이메일 중복 확인 — FW_13_JWT_lab MemberRestController 패턴) */
@RestController
@RequestMapping("/api/v1/public/members")
@RequiredArgsConstructor
@Tag(name = "public-members", description = "회원 가입 · 이메일 중복 확인 (공개 API)")
public class PublicMemberController {

	private final MemberService memberService;

	@PostMapping
	@Operation(summary = "회원 가입", description = "비밀번호를 암호화(BCrypt)해 회원을 등록한다.")
	@ApiResponses({
			@ApiResponse(responseCode = "201", description = "회원 가입 성공"),
			@ApiResponse(responseCode = "400", description = "입력값 오류"),
			@ApiResponse(responseCode = "409", description = "이메일 중복")
	})
	public ResponseEntity<Map<String, Object>> signup(@Validated @RequestBody MemberSignupRequest req) {
		Member created = memberService.signup(req);
		return ResponseEntity.status(HttpStatus.CREATED).body(Map.of("member", created));
	}

	@GetMapping("/check-email")
	@Operation(summary = "이메일 중복 확인", description = "이메일 사용 가능 여부(canUse)를 반환한다.")
	public ResponseEntity<Map<String, Boolean>> checkEmail(@RequestParam String email) {
		return ResponseEntity.ok(Map.of("canUse", memberService.isEmailAvailable(email)));
	}
}
