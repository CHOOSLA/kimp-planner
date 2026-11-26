package com.ssafy.kimpplanner.security.filter;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;

import com.ssafy.kimpplanner.jwt.JWTUtil;
import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.service.MemberService;
import com.ssafy.kimpplanner.security.dto.CustomUserDetails;

import jakarta.servlet.FilterChain;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.extern.slf4j.Slf4j;
import tools.jackson.databind.ObjectMapper;

/**
 * 로그인 인증 필터 (FW_13_JWT_lab 패턴).
 * POST /api/v1/auth/login 요청을 가로채 자격 증명을 검증하고 Access/Refresh 토큰을 발급한다.
 * application/x-www-form-urlencoded 와 application/json 본문을 모두 지원한다.
 */
@Slf4j
public class JWTAuthenticationFilter extends UsernamePasswordAuthenticationFilter {

	private final MemberService memberService;
	private final JWTUtil jwtUtil;
	private final ObjectMapper objectMapper;

	public JWTAuthenticationFilter(AuthenticationManager authenticationManager,
			MemberService memberService, JWTUtil jwtUtil, ObjectMapper objectMapper) {
		super(authenticationManager);
		this.memberService = memberService;
		this.jwtUtil = jwtUtil;
		this.objectMapper = objectMapper;
		this.setFilterProcessesUrl("/api/v1/auth/login");
		this.setUsernameParameter("email");
		this.setPasswordParameter("password");
	}

	@Override
	public Authentication attemptAuthentication(HttpServletRequest request, HttpServletResponse response)
			throws AuthenticationException {
		String contentType = request.getContentType();
		if (contentType != null && contentType.toLowerCase().contains(MediaType.APPLICATION_JSON_VALUE)) {
			try {
				@SuppressWarnings("unchecked")
				Map<String, Object> body = objectMapper.readValue(request.getInputStream(), Map.class);
				String email = body != null && body.get("email") != null ? String.valueOf(body.get("email")).trim().toLowerCase() : "";
				String password = body != null && body.get("password") != null ? String.valueOf(body.get("password")) : "";
				UsernamePasswordAuthenticationToken authRequest = UsernamePasswordAuthenticationToken
						.unauthenticated(email, password);
				setDetails(request, authRequest);
				return this.getAuthenticationManager().authenticate(authRequest);
			} catch (IOException e) {
				throw new org.springframework.security.authentication.BadCredentialsException("로그인 요청 형식이 올바르지 않습니다.", e);
			}
		}
		return super.attemptAuthentication(request, response);
	}

	@Override
	protected void successfulAuthentication(HttpServletRequest request, HttpServletResponse response,
			FilterChain chain, Authentication authentication) {
		CustomUserDetails details = (CustomUserDetails) authentication.getPrincipal();
		Member member = details.getMember();

		String accessToken = jwtUtil.createAccessToken(member);
		String refreshToken = jwtUtil.createRefreshToken(member);
		memberService.updateRefresh(member.getEmail(), refreshToken);

		Map<String, Object> result = new LinkedHashMap<>();
		result.put("accessToken", accessToken);
		result.put("refreshToken", refreshToken);
		result.put("expiresIn", jwtUtil.getAccessExpSeconds());
		result.put("member", Map.of(
				"mno", member.getMno(),
				"name", member.getName(),
				"email", member.getEmail(),
				"role", member.getRole()));

		handleResult(response, result, HttpStatus.OK);
	}

	@Override
	protected void unsuccessfulAuthentication(HttpServletRequest request, HttpServletResponse response,
			AuthenticationException failed) {
		throw failed;
	}

	private void handleResult(HttpServletResponse response, Map<String, ?> data, HttpStatus status) {
		response.setContentType(MediaType.APPLICATION_JSON_VALUE + ";charset=UTF-8");
		try {
			response.setStatus(status.value());
			response.getWriter().write(objectMapper.writeValueAsString(data));
		} catch (IOException e) {
			log.error("로그인 응답 JSON 작성 실패", e);
			response.setStatus(HttpStatus.INTERNAL_SERVER_ERROR.value());
		}
	}
}
