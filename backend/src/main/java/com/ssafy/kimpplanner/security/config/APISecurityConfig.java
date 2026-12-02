package com.ssafy.kimpplanner.security.config;

import java.io.IOException;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.annotation.Order;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.authentication.configuration.AuthenticationConfiguration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;

import com.ssafy.kimpplanner.jwt.JWTUtil;
import com.ssafy.kimpplanner.model.service.MemberService;
import com.ssafy.kimpplanner.security.filter.JWTAuthenticationFilter;
import com.ssafy.kimpplanner.security.filter.JWTVerificationFilter;
import com.ssafy.kimpplanner.security.filter.SecurityExceptionHandlingFilter;
import com.ssafy.kimpplanner.security.service.CustomUserDetailsService;

import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import tools.jackson.databind.ObjectMapper;

/**
 * REST API 전용 Stateless JWT 보안 필터 체인 (FW_13_JWT_lab APISecurityConfig 패턴).
 * - /api/** 경로에 적용되며 세션을 사용하지 않는다.
 * - 필터 순서: SecurityExceptionHandlingFilter -> JWTVerificationFilter -> JWTAuthenticationFilter
 * - CORS 는 Spring Security 필터 단계에서 먼저 적용된다.
 */
@Configuration
@RequiredArgsConstructor
public class APISecurityConfig {

	private final CustomUserDetailsService userDetailsService;
	private final MemberService memberService;
	private final JWTUtil jwtUtil;
	private final ObjectMapper objectMapper;

	@Value("${app.cors.allowed-origins}")
	private String[] allowedOrigins;

	@Bean
	AuthenticationManager authenticationManager(AuthenticationConfiguration authConfig) throws Exception {
		return authConfig.getAuthenticationManager();
	}

	@Bean
	@Order(1)
	SecurityFilterChain apiSecurityFilterChain(HttpSecurity http, AuthenticationManager authenticationManager)
			throws Exception {
		http.securityMatcher("/api/**")
				.userDetailsService(userDetailsService)
				.cors(Customizer.withDefaults())
				.csrf(csrf -> csrf.disable())
				.sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS));

		http.authorizeHttpRequests(authorize -> authorize
				.requestMatchers(HttpMethod.OPTIONS, "/**").permitAll()
				.requestMatchers("/api/v1/auth/**", "/api/v1/public/**", "/api/v1/market/**", "/api/v1/health",
						"/api/v1/ai/status").permitAll()
				.requestMatchers(HttpMethod.GET, "/api/v1/members").hasRole("ADMIN")
				.anyRequest().authenticated());

		http.exceptionHandling(ex -> ex
				.authenticationEntryPoint((req, res, authEx) -> writeError(res, HttpStatus.UNAUTHORIZED,
						"UNAUTHORIZED", "로그인이 필요합니다. 먼저 로그인해 주세요."))
				.accessDeniedHandler((req, res, deniedEx) -> writeError(res, HttpStatus.FORBIDDEN,
						"FORBIDDEN", "이 요청을 수행할 권한이 없습니다.")));

		JWTAuthenticationFilter authFilter = new JWTAuthenticationFilter(
				authenticationManager, memberService, jwtUtil, objectMapper);
		JWTVerificationFilter verfFilter = new JWTVerificationFilter(jwtUtil, userDetailsService);
		SecurityExceptionHandlingFilter exFilter = new SecurityExceptionHandlingFilter(objectMapper);

		http.addFilterAt(authFilter, UsernamePasswordAuthenticationFilter.class)
				.addFilterBefore(verfFilter, JWTAuthenticationFilter.class)
				.addFilterBefore(exFilter, JWTVerificationFilter.class);

		return http.build();
	}

	@Bean
	CorsConfigurationSource corsConfigurationSource() {
		CorsConfiguration configuration = new CorsConfiguration();
		configuration.setAllowedOrigins(Arrays.asList(allowedOrigins));
		configuration.setAllowedMethods(List.of("GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD"));
		configuration.setAllowedHeaders(List.of("*"));
		configuration.setExposedHeaders(List.of("Idempotent-Replay", "Retry-After", "Authorization"));

		UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
		source.registerCorsConfiguration("/api/**", configuration);
		return source;
	}

	private void writeError(HttpServletResponse response, HttpStatus status, String code, String detail)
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
