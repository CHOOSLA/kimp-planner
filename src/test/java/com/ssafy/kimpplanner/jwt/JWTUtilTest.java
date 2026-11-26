package com.ssafy.kimpplanner.jwt;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.Map;

import org.junit.jupiter.api.Test;

import com.ssafy.kimpplanner.model.dto.Member;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.ExpiredJwtException;
import io.jsonwebtoken.JwtException;

class JWTUtilTest {

	private static final String SECRET = "kimp-planner-test-secret-key-at-least-32-bytes-long-2026";

	@Test
	void accessAndRefreshTokenRoundTrip() {
		JWTUtil util = new JWTUtil(30, 60, SECRET);
		Member m = Member.builder().mno(7).name("테스터").email("tester@ssafy.com").role("USER").build();

		String access = util.createAccessToken(m);
		Claims ac = util.getClaims(access);
		assertThat(ac.getSubject()).isEqualTo(JWTUtil.SUBJECT_ACCESS);
		assertThat(ac.get("email")).isEqualTo("tester@ssafy.com");
		assertThat(ac.get("role")).isEqualTo("USER");
		assertThat(((Number) ac.get("mno")).intValue()).isEqualTo(7);

		String refresh = util.createRefreshToken(m);
		Claims rc = util.getClaims(refresh);
		assertThat(rc.getSubject()).isEqualTo(JWTUtil.SUBJECT_REFRESH);
		assertThat(rc.get("email")).isEqualTo("tester@ssafy.com");
	}

	@Test
	void tamperedTokenThrowsJwtException() {
		JWTUtil util = new JWTUtil(30, 60, SECRET);
		Member m = Member.builder().mno(1).name("관리자").email("admin@ssafy.com").role("ADMIN").build();
		String token = util.createAccessToken(m);
		String tampered = token.substring(0, token.length() - 4) + "AAAA";

		assertThatThrownBy(() -> util.getClaims(tampered)).isInstanceOf(JwtException.class);
	}

	@Test
	void expiredTokenThrowsExpiredJwtException() {
		JWTUtil util = new JWTUtil(30, 60, SECRET);
		String expired = util.create(JWTUtil.SUBJECT_ACCESS, -1, Map.of("email", "old@ssafy.com"));

		assertThatThrownBy(() -> util.getClaims(expired)).isInstanceOf(ExpiredJwtException.class);
	}
}
