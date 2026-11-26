package com.ssafy.kimpplanner.model.service;

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.model.dao.MemberDao;
import com.ssafy.kimpplanner.model.dao.PlanDao;
import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.dto.MemberSignupRequest;
import com.ssafy.kimpplanner.model.dto.MemberUpdateRequest;
import com.ssafy.kimpplanner.model.dto.Page;
import com.ssafy.kimpplanner.model.dto.SearchCondition;

import lombok.RequiredArgsConstructor;

/** 회원 관리 서비스 (FW_07 / FW_13 패턴: BCrypt 비밀번호 암호화, Refresh 토큰 관리, 페이징 검색) */
@Service
@RequiredArgsConstructor
public class MemberService {
	private static final DateTimeFormatter TS = DateTimeFormatter.ISO_OFFSET_DATE_TIME;
	private static final ZoneId KST = ZoneId.of("Asia/Seoul");

	private final MemberDao memberDao;
	private final PlanDao planDao;
	private final PasswordEncoder passwordEncoder;

	@Transactional
	public Member signup(MemberSignupRequest req) {
		String email = req.email().trim().toLowerCase();
		if (memberDao.selectByEmail(email) != null) {
			throw new ApiException(HttpStatus.CONFLICT, "EMAIL_DUPLICATE", "이미 사용 중인 이메일입니다.");
		}
		Member member = Member.builder()
				.name(req.name().trim())
				.email(email)
				.password(passwordEncoder.encode(req.password()))
				.role("USER")
				.createdAt(now())
				.build();
		memberDao.insert(member);
		return memberDao.selectById(member.getMno());
	}

	public boolean isEmailAvailable(String email) {
		if (email == null || email.isBlank()) return false;
		return memberDao.selectByEmail(email.trim().toLowerCase()) == null;
	}

	public Member findByEmail(String email) {
		Member member = memberDao.selectByEmail(email);
		if (member == null) {
			throw new ApiException(HttpStatus.NOT_FOUND, "MEMBER_NOT_FOUND", "해당 회원을 찾을 수 없습니다.");
		}
		return member;
	}

	/** 1:N 조인으로 회원과 송금 계획 목록을 함께 조회 */
	public Member selectDetail(String email) {
		return memberDao.selectDetail(email);
	}

	public Page<Member> search(SearchCondition condition) {
		int totalItems = memberDao.getTotalCount(condition);
		List<Member> list = memberDao.search(condition);
		return Page.of(condition, totalItems, list);
	}

	@Transactional
	public Member updateProfile(String email, MemberUpdateRequest req) {
		Member current = findByEmail(email);
		if (req.name() != null && !req.name().isBlank()) {
			current.setName(req.name().trim());
			memberDao.update(current);
		}
		if (req.password() != null && !req.password().isBlank()) {
			memberDao.updatePassword(email, passwordEncoder.encode(req.password()));
		}
		return memberDao.selectDetail(email);
	}

	@Transactional
	public int updateRefresh(String email, String refresh) {
		return memberDao.updateRefresh(email, refresh);
	}

	@Transactional
	public void delete(int mno) {
		if (memberDao.selectById(mno) == null) {
			throw new ApiException(HttpStatus.NOT_FOUND, "MEMBER_NOT_FOUND", "해당 회원을 찾을 수 없습니다.");
		}
		planDao.deleteByMno(mno);
		memberDao.delete(mno);
	}

	private static String now() {
		return LocalDateTime.now(KST).atZone(KST).withNano(0).format(TS);
	}
}
