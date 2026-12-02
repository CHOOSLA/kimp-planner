package com.ssafy.kimpplanner;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * 서비스 백엔드 (Spring Boot 4.1 + MySQL + MyBatis + Spring Security JWT)
 * - 화면이 부르는 단일 입구: 인증(JWT), 회원/계획 관리(MySQL + MyBatis), 대화/캘린더/시세/로그(AI 서버 게이트웨이)
 * - 동시성: 세션별 단일 실행, 중복 전송 흡수(Idempotency-Key), AI 호출 동시 수 제한,
 *   회원 행 잠금(FOR UPDATE) 기반 겹침 감지, version 낙관적 잠금
 */
@SpringBootApplication
@EnableScheduling
public class KimpPlannerApplication {
	public static void main(String[] args) {
		SpringApplication.run(KimpPlannerApplication.class, args);
	}
}
