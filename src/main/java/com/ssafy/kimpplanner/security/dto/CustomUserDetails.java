package com.ssafy.kimpplanner.security.dto;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;

import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;

import com.ssafy.kimpplanner.model.dto.Member;

import lombok.Getter;
import lombok.NonNull;
import lombok.RequiredArgsConstructor;

/** Spring Security 인증 주체 (FW_13_JWT_lab 패턴) */
@Getter
@RequiredArgsConstructor
public class CustomUserDetails implements UserDetails {
	private static final long serialVersionUID = 1L;

	private final @NonNull Member member;

	@Override
	public Collection<? extends GrantedAuthority> getAuthorities() {
		List<GrantedAuthority> roles = new ArrayList<>();
		if (member.getRole() != null) {
			roles.add(new SimpleGrantedAuthority("ROLE_" + member.getRole()));
		}
		return roles;
	}

	@Override
	public String getPassword() {
		return member.getPassword();
	}

	@Override
	public String getUsername() {
		return member.getEmail();
	}

	public int getMno() {
		return member.getMno();
	}

	public boolean isAdmin() {
		return "ADMIN".equalsIgnoreCase(member.getRole());
	}
}
