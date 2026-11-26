package com.ssafy.kimpplanner.model.dto;

import java.util.Set;

import lombok.EqualsAndHashCode;
import lombok.ToString;

/** 회원 목록 동적 검색 및 페이징 조건 (FW_07_mybatis_lab 패턴) */
@EqualsAndHashCode
@ToString
public class SearchCondition {
	private static final Set<String> ALLOWED_KEYS = Set.of("name", "email", "role");

	private String key;
	private String word;
	private int currentPage = 1;
	private int itemsPerPage = 10;

	public SearchCondition() {
	}

	public SearchCondition(String key, String word, int currentPage) {
		this.setKey(key);
		this.word = word;
		this.currentPage = Math.max(currentPage, 1);
	}

	public int getOffset() {
		return (Math.max(currentPage, 1) - 1) * Math.max(itemsPerPage, 1);
	}

	public boolean hasKeyword() {
		return normalizedKey() != null && word != null && !word.isBlank();
	}

	public String normalizedKey() {
		if (key == null || key.isBlank()) return null;
		String normalized = key.trim().toLowerCase();
		return ALLOWED_KEYS.contains(normalized) ? normalized : null;
	}

	public String getKey() { return key; }
	public void setKey(String key) {
		if (key != null) {
			String normalized = key.trim().toLowerCase();
			this.key = ALLOWED_KEYS.contains(normalized) ? normalized : null;
		} else {
			this.key = null;
		}
	}

	public String getWord() { return word; }
	public void setWord(String word) { this.word = word; }

	public int getCurrentPage() { return currentPage; }
	public void setCurrentPage(int currentPage) { this.currentPage = Math.max(currentPage, 1); }

	public int getItemsPerPage() { return itemsPerPage; }
	public void setItemsPerPage(int itemsPerPage) { this.itemsPerPage = Math.max(1, Math.min(itemsPerPage, 100)); }
}
