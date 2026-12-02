package com.ssafy.kimpplanner.config;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;

import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

import com.ssafy.kimpplanner.model.dao.MemberDao;
import com.ssafy.kimpplanner.model.dto.Member;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;

/** 최초 실행 시 데모 계정(관리자/일반 사용자)을 BCrypt 암호화해 시드한다 */
@Component
@RequiredArgsConstructor
@Slf4j
public class DataInitializer implements ApplicationRunner {
	private static final DateTimeFormatter TS = DateTimeFormatter.ISO_OFFSET_DATE_TIME;
	private static final ZoneId KST = ZoneId.of("Asia/Seoul");

	private final MemberDao memberDao;
	private final PasswordEncoder passwordEncoder;

	@Override
	public void run(ApplicationArguments args) {
		seedIfMissing("관리자", "admin@ssafy.com", "1234", "ADMIN");
		seedIfMissing("사용자", "user@ssafy.com", "1234", "USER");
	}

	private void seedIfMissing(String name, String email, String rawPassword, String role) {
		if (memberDao.selectByEmail(email) == null) {
			Member member = Member.builder()
					.name(name)
					.email(email)
					.password(passwordEncoder.encode(rawPassword))
					.role(role)
					.createdAt(LocalDateTime.now(KST).atZone(KST).withNano(0).format(TS))
					.build();
			memberDao.insert(member);
			log.info("기본 계정 생성: {} ({})", email, role);
		}
	}
}
