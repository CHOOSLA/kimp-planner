package com.ssafy.kimpplanner.controller;

import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.ModelAttribute;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.kimpplanner.exception.ApiException;
import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.dto.MemberUpdateRequest;
import com.ssafy.kimpplanner.model.dto.Page;
import com.ssafy.kimpplanner.model.dto.SearchCondition;
import com.ssafy.kimpplanner.model.service.MemberService;
import com.ssafy.kimpplanner.security.dto.CustomUserDetails;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;

/** 인증된 회원 관리 API (FW_10_rest_lab AuthRestController + FW_13_JWT_lab 패턴) */
@RestController
@RequestMapping("/api/v1/members")
@RequiredArgsConstructor
@Tag(name = "members", description = "내 프로필 · 회원 목록 조회(관리자) · 수정 · 탈퇴 (JWT 인증 필요)")
public class MemberController {

	private final MemberService memberService;

	@GetMapping("/me")
	@Operation(summary = "내 정보 및 송금 계획 조회", description = "MyBatis 1:N collection 조인으로 내 정보와 송금 계획 목록을 반환한다.")
	public ResponseEntity<Map<String, Object>> me(@AuthenticationPrincipal CustomUserDetails user) {
		Member detail = memberService.selectDetail(user.getUsername());
		return ResponseEntity.ok(Map.of("member", detail));
	}

	@PutMapping("/me")
	@Operation(summary = "내 정보 수정", description = "이름 또는 비밀번호를 변경한다.")
	public ResponseEntity<Map<String, Object>> updateMe(
			@AuthenticationPrincipal CustomUserDetails user,
			@Validated @RequestBody MemberUpdateRequest req) {
		Member updated = memberService.updateProfile(user.getUsername(), req);
		return ResponseEntity.ok(Map.of("member", updated));
	}

	@GetMapping
	@Operation(summary = "회원 목록 검색/페이징 (ADMIN)", description = "관리자 권한으로 회원 목록을 검색·페이징 조회한다.")
	public ResponseEntity<Map<String, Object>> list(@ModelAttribute SearchCondition condition) {
		Page<Member> page = memberService.search(condition);
		return ResponseEntity.ok(Map.of("page", page));
	}

	@DeleteMapping("/{mno}")
	@Operation(summary = "회원 삭제 (본인 또는 ADMIN)", description = "회원과 연결된 송금 계획을 트랜잭션으로 함께 삭제한다.")
	public ResponseEntity<Void> delete(@AuthenticationPrincipal CustomUserDetails user, @PathVariable int mno) {
		if (!user.isAdmin() && user.getMno() != mno) {
			throw new ApiException(HttpStatus.FORBIDDEN, "FORBIDDEN", "다른 회원을 삭제할 권한이 없습니다.");
		}
		memberService.delete(mno);
		return ResponseEntity.noContent().build();
	}
}
