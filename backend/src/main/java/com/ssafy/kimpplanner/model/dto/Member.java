package com.ssafy.kimpplanner.model.dto;

import java.util.ArrayList;
import java.util.List;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/** 회원 정보 (member 테이블). 1:N 관계로 보유한 송금 계획 목록(plans)을 가질 수 있다 */
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
@JsonInclude(JsonInclude.Include.NON_NULL)
public class Member {
	private Integer mno;
	private String name;
	private String email;

	@JsonProperty(access = JsonProperty.Access.WRITE_ONLY)
	private String password;

	private String role;

	@JsonIgnore
	private String refresh;

	private String createdAt;

	@Builder.Default
	private List<Plan> plans = new ArrayList<>();
}
