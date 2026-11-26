package com.ssafy.kimpplanner.security.filter;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.core.AuthenticationException;
import org.springframework.web.filter.OncePerRequestFilter;

import io.jsonwebtoken.JwtException;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import tools.jackson.databind.ObjectMapper;

/**
 * Spring Security 필터 체인 최외곽 예외 처리 필터 (FW_13_JWT_lab 패턴).
 * JWT 검증 오류 및 로그인 실패 예외를 일관된 JSON 응답({status, code, detail, message})으로 변환한다.
 */
@Slf4j
@RequiredArgsConstructor
public class SecurityExceptionHandlingFilter extends OncePerRequestFilter {

	private final ObjectMapper objectMapper;

	@Override
	protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
			FilterChain filterChain) throws ServletException, IOException {
		try {
			filterChain.doFilter(request, response);
		} catch (JwtException e) {
			log.debug("JWT 예외 발생: {}, {}", request.getRequestURI(), e.getMessage());
			setErrorResponse(response, HttpStatus.UNAUTHORIZED, "TOKEN_ERROR", "유효하지 않거나 만료된 토큰입니다.");
		} catch (AuthenticationException e) {
			log.debug("로그인 인증 실패: {}, {}", request.getRequestURI(), e.getMessage());
			setErrorResponse(response, HttpStatus.UNAUTHORIZED, "AUTH_FAILED", "이메일 또는 비밀번호가 올바르지 않습니다.");
		} catch (Exception e) {
			log.error("보안 필터 내부 오류: {}, {}", request.getRequestURI(), e.getMessage(), e);
			setErrorResponse(response, HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL", "요청을 처리하지 못했습니다.");
		}
	}

	private void setErrorResponse(HttpServletResponse response, HttpStatus status, String code, String detail)
			throws IOException {
		response.setStatus(status.value());
		response.setContentType(MediaType.APPLICATION_JSON_VALUE + ";charset=UTF-8");

		Map<String, Object> body = new LinkedHashMap<>();
		body.put("status", status.value());
		body.put("code", code);
		body.put("detail", detail);
		body.put("message", detail);
		response.getWriter().write(objectMapper.writeValueAsString(body));
	}
}
