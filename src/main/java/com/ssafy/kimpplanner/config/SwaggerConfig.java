package com.ssafy.kimpplanner.config;

import org.springdoc.core.models.GroupedOpenApi;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import io.swagger.v3.oas.annotations.OpenAPIDefinition;
import io.swagger.v3.oas.annotations.enums.SecuritySchemeType;
import io.swagger.v3.oas.annotations.info.Info;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.security.SecurityScheme;

/**
 * OpenAPI / Swagger UI 설정 (FW_10_rest_lab + FW_13_JWT_lab 패턴).
 * 우측 상단 Authorize 버튼으로 JWT Bearer 토큰을 입력해 보호 API 를 테스트할 수 있다.
 */
@Configuration
@OpenAPIDefinition(
		info = @Info(
				title = "김프 송금 플래너 API 명세서",
				description = "MySQL · MyBatis · REST · JWT Security 기반 백엔드 및 AI Agent 게이트웨이",
				version = "v1"),
		security = @SecurityRequirement(name = "BearerAuth"))
@SecurityScheme(
		name = "BearerAuth",
		type = SecuritySchemeType.HTTP,
		scheme = "bearer",
		bearerFormat = "JWT")
public class SwaggerConfig {

	@Bean
	GroupedOpenApi authAndPublicApi() {
		return GroupedOpenApi.builder()
				.group("1. 인증 · 공개 API")
				.pathsToMatch("/api/v1/auth/**", "/api/v1/public/**", "/api/v1/market/**", "/api/v1/health")
				.build();
	}

	@Bean
	GroupedOpenApi planApi() {
		return GroupedOpenApi.builder()
				.group("2. 송금 계획 API")
				.pathsToMatch("/api/v1/plans/**")
				.build();
	}

	@Bean
	GroupedOpenApi memberApi() {
		return GroupedOpenApi.builder()
				.group("3. 회원 API")
				.pathsToMatch("/api/v1/members/**")
				.build();
	}

	@Bean
	GroupedOpenApi aiAndOpsApi() {
		return GroupedOpenApi.builder()
				.group("4. AI · 캘린더 · 로그 API")
				.pathsToMatch("/api/v1/chat/**", "/api/v1/calendar/**", "/api/v1/logs/**")
				.build();
	}
}
