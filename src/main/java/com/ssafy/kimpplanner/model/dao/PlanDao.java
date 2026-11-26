package com.ssafy.kimpplanner.model.dao;

import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.ssafy.kimpplanner.model.dto.Plan;
import com.ssafy.kimpplanner.model.dto.PlanSearchCondition;

@Mapper
public interface PlanDao {
	int insert(Plan plan);

	List<Plan> findAll();

	List<Plan> findAllByMno(@Param("mno") int mno);

	Plan findById(@Param("id") long id);

	/** N:1 JOIN — 계획과 작성자(Member) 정보를 함께 조회 */
	Plan findDetail(@Param("id") long id);

	List<Plan> findOverlaps(@Param("mno") int mno, @Param("planDate") String planDate,
			@Param("startTime") String startTime, @Param("endTime") String endTime,
			@Param("exceptId") long exceptId);

	int getTotalCount(PlanSearchCondition condition);

	List<Plan> search(PlanSearchCondition condition);

	int update(Plan plan);

	int delete(@Param("id") long id);

	int deleteByMno(@Param("mno") int mno);
}
