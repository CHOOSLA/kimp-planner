package com.ssafy.kimpplanner.config;

import java.net.http.HttpClient;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.web.client.RestClient;

import com.ssafy.kimpplanner.gateway.AiProperties;
import com.ssafy.kimpplanner.model.dao.PlanDao;

/**
 * 애플리케이션 공통 설정 (FW_07_mybatis_lab @MapperScan + AI RestClient 빈 등록).
 * CORS 는 Spring Security Filter 단계(APISecurityConfig.corsConfigurationSource)에서 처리한다.
 */
@Configuration
@MapperScan(basePackageClasses = { PlanDao.class })
@EnableConfigurationProperties(AiProperties.class)
public class AppConfig {

	/** AI 서버 호출용. 연결은 빨리 포기하고(서버 꺼짐), 응답은 LLM 시간을 감안해 길게 기다린다 */
	@Bean
	RestClient aiRestClient(AiProperties props) {
		HttpClient http = HttpClient.newBuilder().connectTimeout(props.connectTimeout())
				.version(HttpClient.Version.HTTP_1_1).build();
		JdkClientHttpRequestFactory factory = new JdkClientHttpRequestFactory(http);
		factory.setReadTimeout(props.readTimeout());
		return RestClient.builder().baseUrl(props.baseUrl()).requestFactory(factory).build();
	}
}
