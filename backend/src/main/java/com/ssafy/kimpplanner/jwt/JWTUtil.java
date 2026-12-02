package com.ssafy.kimpplanner.jwt;

import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.Map;
import java.util.UUID;

import javax.crypto.SecretKey;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.model.dto.Member;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jws;
import io.jsonwebtoken.JwtParser;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import lombok.extern.slf4j.Slf4j;

/** JWT 발급 및 검증 유틸리티 (FW_13_JWT_lab 패턴, jjwt 0.13.0) */
@Component
@Slf4j
public class JWTUtil {
	public static final String SUBJECT_ACCESS = "accessToken";
	public static final String SUBJECT_REFRESH = "refreshToken";

	private final long accessExpMin;
	private final long refreshExpMin;
	private final SecretKey key;
	private final JwtParser jwtParser;

	public JWTUtil(
			@Value("${kimp.jwt.access-expmin}") long accessExpMin,
			@Value("${kimp.jwt.refresh-expmin}") long refreshExpMin,
			@Value("${kimp.jwt.secret-string}") String secretKeyString) {
		this.accessExpMin = accessExpMin;
		this.refreshExpMin = refreshExpMin;
		this.key = Keys.hmacShaKeyFor(secretKeyString.getBytes(StandardCharsets.UTF_8));
		this.jwtParser = Jwts.parser().verifyWith(this.key).build();
	}

	public String createAccessToken(Member member) {
		String role = member.getRole() != null ? member.getRole() : "USER";
		return create(SUBJECT_ACCESS, accessExpMin, Map.of(
				"mno", member.getMno(),
				"email", member.getEmail(),
				"name", member.getName(),
				"role", role));
	}

	public String createRefreshToken(Member member) {
		return create(SUBJECT_REFRESH, refreshExpMin, Map.of(
				"mno", member.getMno(),
				"email", member.getEmail()));
	}

	public String create(String subject, long expireMin, Map<String, Object> claims) {
		Date now = new Date();
		Date expireDate = new Date(now.getTime() + 1000L * 60L * expireMin);
		String jwt = Jwts.builder()
				.id(UUID.randomUUID().toString())
				.subject(subject)
				.claims(claims)
				.issuedAt(now)
				.expiration(expireDate)
				.signWith(key)
				.compact();
		log.debug("{} 토큰 발행 완료 (만료 {}분)", subject, expireMin);
		return jwt;
	}

	public Claims getClaims(String jwt) {
		Jws<Claims> jws = jwtParser.parseSignedClaims(jwt);
		return jws.getPayload();
	}

	public long getAccessExpSeconds() {
		return accessExpMin * 60L;
	}

	public long getRefreshExpSeconds() {
		return refreshExpMin * 60L;
	}
}
