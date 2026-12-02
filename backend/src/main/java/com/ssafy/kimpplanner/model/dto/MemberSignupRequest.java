package com.ssafy.kimpplanner.model.dto;

import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** 회원 가입 요청 */
public record MemberSignupRequest(
		@NotBlank(message = "이름은 필수입니다.") @Size(max = 50) String name,
		@NotBlank(message = "이메일은 필수입니다.") @Email(message = "이메일 형식이 올바르지 않습니다.") @Size(max = 100) String email,
		@NotBlank(message = "비밀번호는 필수입니다.") @Size(min = 4, max = 100, message = "비밀번호는 4자 이상이어야 합니다.") String password) {
}
