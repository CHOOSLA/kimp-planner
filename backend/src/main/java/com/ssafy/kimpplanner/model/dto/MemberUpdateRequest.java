package com.ssafy.kimpplanner.model.dto;

import jakarta.validation.constraints.Size;

/** 회원 정보 수정 요청 (이름 또는 비밀번호 변경) */
public record MemberUpdateRequest(
		@Size(min = 1, max = 50, message = "이름은 1~50자여야 합니다.") String name,
		@Size(min = 4, max = 100, message = "비밀번호는 4자 이상이어야 합니다.") String password) {
}
