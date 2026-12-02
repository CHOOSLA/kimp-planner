package com.ssafy.kimpplanner.security.service;

import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.stereotype.Service;

import com.ssafy.kimpplanner.model.dao.MemberDao;
import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.security.dto.CustomUserDetails;

import lombok.RequiredArgsConstructor;

/** 이메일 기준으로 회원 정보를 로드하는 UserDetailsService (FW_13_JWT_lab 패턴) */
@Service
@RequiredArgsConstructor
public class CustomUserDetailsService implements UserDetailsService {

	private final MemberDao memberDao;

	@Override
	public UserDetails loadUserByUsername(String username) throws UsernameNotFoundException {
		Member member = memberDao.selectByEmail(username);
		if (member == null) {
			throw new UsernameNotFoundException("등록되지 않은 이메일입니다: " + username);
		}
		return new CustomUserDetails(member);
	}
}
