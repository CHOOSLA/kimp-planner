package com.ssafy.kimpplanner.model.dto;

import java.util.List;

/** 저장 결과. 같은 날짜에 시간이 겹치는 계획이 있어도 저장은 하고 overlaps 로 알린다 (F3015) */
public record PlanSaveResult(Plan plan, List<Plan> overlaps) {
}
