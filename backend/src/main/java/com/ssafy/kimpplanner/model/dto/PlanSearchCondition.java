package com.ssafy.kimpplanner.model.dto;

import java.util.List;

import lombok.Data;

/** 송금 계획 동적 검색 및 페이징 조건 (MyBatis where/if/foreach 활용) */
@Data
public class PlanSearchCondition {
	private Integer mno;
	private String symbol;
	private List<String> symbols;
	private String direction;
	private String fromDate;
	private String toDate;
	private String keyword;
	private int currentPage = 1;
	private int itemsPerPage = 10;

	public int getOffset() {
		return (Math.max(currentPage, 1) - 1) * Math.max(itemsPerPage, 1);
	}

	public void setCurrentPage(int currentPage) {
		this.currentPage = Math.max(currentPage, 1);
	}

	public void setItemsPerPage(int itemsPerPage) {
		this.itemsPerPage = Math.max(1, Math.min(itemsPerPage, 100));
	}
}
