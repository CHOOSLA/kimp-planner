package com.ssafy.kimpplanner.model.dto;

import com.fasterxml.jackson.annotation.JsonInclude;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/** 송금 계획 (plans 테이블 한 행). 회원(mno)에 속한다 */
@Data
@NoArgsConstructor
@AllArgsConstructor
@Builder
@JsonInclude(JsonInclude.Include.NON_NULL)
public class Plan {
	private Long id;
	private Integer mno;
	private String title;
	private String symbol;
	private String direction;
	private Long amountKrw;
	private String planDate;
	private String startTime;
	private String endTime;
	private Double premiumPct;
	private String memo;
	private Integer version;
	private String createdAt;
	private String updatedAt;

	/** N:1 연관 조회(findDetail) 시 채워진다 */
	private Member member;
}
