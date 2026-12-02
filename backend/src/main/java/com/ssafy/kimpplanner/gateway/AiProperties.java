package com.ssafy.kimpplanner.gateway;

import java.time.Duration;

import org.springframework.boot.context.properties.ConfigurationProperties;

/** application.properties 의 ai.* 설정 */
@ConfigurationProperties(prefix = "ai")
public record AiProperties(String baseUrl, Duration connectTimeout, Duration readTimeout, int maxConcurrent,
		Duration acquireWait, Duration idempotencyTtl) {
}
