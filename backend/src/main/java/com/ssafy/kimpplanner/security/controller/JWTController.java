package com.ssafy.kimpplanner.security.controller;

import java.util.Map;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.jwt.JWTUtil;
import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.service.MemberService;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;

/**
 * JWT 인증 컨트롤러 (FW_13_JWT_lab JWTController 패턴).
 * - POST /api/v1/auth/login : 실제 처리는 JWTAuthenticationFilter 가 가로챈다 (Swagger 명세용)
 * - POST /api/v1/auth/refresh : Refresh Token Rotation (새 Access + 새 Refresh 발급 및 DB 갱신)
 * - POST /api/v1/auth/logout : DB 의 Refresh Token 폐기
 */
@RestController
@RequestMapping("/api/v1/auth")
@RequiredArgsConstructor
@Slf4j
@Tag(name = "auth", description = "JWT 로그인 · 토큰 갱신(RTR) · 로그아웃")
public class JWTController {

	private final JWTUtil jwtUtil;
	private final MemberService memberService;

	@PostMapping("/refresh")
	@Operation(summary = "Access Token 갱신 (Refresh Token Rotation)",
			description = "Refresh-Token 헤더의 토큰을 DB 저장값과 대조한 뒤 새 Access Token 과 새 Refresh Token 을 발급한다.")
	public ResponseEntity<Map<String, Object>> refreshAccessToken(
			@RequestHeader(value = "Refresh-Token", required = false) String refreshToken) {
		Member member = validateRefreshAndGetMember(refreshToken);

		if (member == null || member.getRefresh() == null || !refreshToken.equals(member.getRefresh())) {
			log.warn("유효하지 않거나 일치하지 않는 Refresh Token 요청");
			throw new JwtException("Invalid or mismatched refresh token");
		}

		String newAccessToken = jwtUtil.createAccessToken(member);
		String newRefreshToken = jwtUtil.createRefreshToken(member);
		memberService.updateRefresh(member.getEmail(), newRefreshToken);

		return ResponseEntity.ok(Map.of(
				"accessToken", newAccessToken,
				"refreshToken", newRefreshToken,
				"expiresIn", jwtUtil.getAccessExpSeconds()));
	}

	@PostMapping("/logout")
	@Operation(summary = "로그아웃", description = "DB 에 저장된 Refresh Token 을 무효화한다.")
	public ResponseEntity<Map<String, String>> logout(
			@RequestHeader(value = "Refresh-Token", required = false) String refreshToken) {
		if (refreshToken != null && !refreshToken.isBlank()) {
			try {
				Member member = validateRefreshAndGetMember(refreshToken);
				if (member != null && refreshToken.equals(member.getRefresh())) {
					memberService.updateRefresh(member.getEmail(), null);
				}
			} catch (JwtException e) {
				log.debug("만료되었거나 잘못된 토큰으로 로그아웃 요청: {}", e.getMessage());
			}
		}
		return ResponseEntity.ok(Map.of("accessToken", "", "refreshToken", "", "message", "로그아웃되었습니다."));
	}

	/**
	 * Swagger UI 명세 노출용 더미 엔드포인트.
	 * 실제 요청은 JWTAuthenticationFilter 가 먼저 가로채어 인증과 토큰 발급을 수행한다.
	 */
	@PostMapping("/login")
	@Operation(summary = "일반 로그인 (JWT 발급)",
			description = "이메일과 비밀번호로 로그인해 Access Token 과 Refresh Token 을 발급받는다. (데모 계정: user@ssafy.com / 1234 또는 admin@ssafy.com / 1234)")
	public ResponseEntity<Map<String, String>> dummyLogin(
			@RequestParam(defaultValue = "user@ssafy.com") String email,
			@RequestParam(defaultValue = "1234") String password) {
		return ResponseEntity.ok(Map.of("accessToken", "string", "refreshToken", "string"));
	}

	private Member validateRefreshAndGetMember(String refreshToken) {
		if (refreshToken == null || refreshToken.isBlank()) {
			throw new JwtException("Refresh token is required");
		}
		Claims claims = jwtUtil.getClaims(refreshToken);
		if (!JWTUtil.SUBJECT_REFRESH.equals(claims.getSubject())) {
			throw new JwtException("Refresh Token 이 아닙니다.");
		}
		String email = claims.get("email", String.class);
		if (email == null || email.isBlank()) {
			throw new JwtException("Invalid refresh token: email claim missing");
		}
		return memberService.selectDetail(email);
	}
}
