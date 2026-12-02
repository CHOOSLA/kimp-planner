package com.ssafy.kimpplanner.security.filter;

import java.io.IOException;

import org.springframework.http.HttpHeaders;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.web.filter.OncePerRequestFilter;

import com.ssafy.kimpplanner.jwt.JWTUtil;
import com.ssafy.kimpplanner.security.service.CustomUserDetailsService;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.JwtException;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;

/**
 * Authorization: Bearer <JWT> 검증 필터 (FW_13_JWT_lab 패턴).
 * Access Token 만 허용하며(Refresh Token 오용 차단), 검증 성공 시 SecurityContextHolder 에 인증 정보를 적재한다.
 */
@RequiredArgsConstructor
@Slf4j
public class JWTVerificationFilter extends OncePerRequestFilter {
	private final JWTUtil jwtUtil;
	private final CustomUserDetailsService userDetailsService;

	private String extractToken(HttpServletRequest request) {
		String bearerToken = request.getHeader(HttpHeaders.AUTHORIZATION);
		if (bearerToken != null && bearerToken.startsWith("Bearer ")) {
			String token = bearerToken.substring(7).trim();
			return token.isEmpty() ? null : token;
		}
		return null;
	}

	@Override
	public void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
			FilterChain filterChain) throws ServletException, IOException {
		String token = extractToken(request);
		if (token != null) {
			Claims claims = jwtUtil.getClaims(token);
			if (!JWTUtil.SUBJECT_ACCESS.equals(claims.getSubject())) {
				throw new JwtException("Access Token 이 아닙니다.");
			}
			Object emailObj = claims.get("email");
			if (emailObj == null) {
				throw new JwtException("토큰에 email 클레임이 없습니다.");
			}
			UserDetails details = userDetailsService.loadUserByUsername(emailObj.toString());
			var authToken = UsernamePasswordAuthenticationToken.authenticated(details, null, details.getAuthorities());
			SecurityContextHolder.getContext().setAuthentication(authToken);
		}
		filterChain.doFilter(request, response);
	}
}
