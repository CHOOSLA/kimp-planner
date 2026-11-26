package com.ssafy.kimpplanner.model.dto;

import java.util.List;

import lombok.Getter;
import lombok.Setter;
import lombok.ToString;

/** 페이징 응답 래퍼 (FW_07_mybatis_lab Page<T> 패턴) */
@Getter
@Setter
@ToString
public class Page<T> {
	private int currentPage;
	private int itemsPerPage;
	private int navSize = 5;
	private int totalItems;
	private List<T> list;

	private int totalPages;
	private boolean hasPre;
	private boolean hasNext;
	private int startPage;
	private int endPage;

	public Page(int currentPage, int itemsPerPage, int totalItems, List<T> list) {
		this.currentPage = Math.max(currentPage, 1);
		this.itemsPerPage = Math.max(itemsPerPage, 1);
		this.totalItems = totalItems;
		this.list = list;

		this.totalPages = (int) Math.ceil((double) totalItems / this.itemsPerPage);
		this.startPage = (this.currentPage - 1) / navSize * navSize + 1;
		this.endPage = this.totalPages == 0 ? 0 : Math.min(startPage + navSize - 1, totalPages);
		this.hasPre = startPage > 1;
		this.hasNext = endPage < totalPages;
	}

	public static <T> Page<T> of(SearchCondition condition, int totalItems, List<T> list) {
		return new Page<>(condition.getCurrentPage(), condition.getItemsPerPage(), totalItems, list);
	}

	public static <T> Page<T> of(PlanSearchCondition condition, int totalItems, List<T> list) {
		return new Page<>(condition.getCurrentPage(), condition.getItemsPerPage(), totalItems, list);
	}
}
