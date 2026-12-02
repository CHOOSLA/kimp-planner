package com.ssafy.kimpplanner.model.dao;

import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.ssafy.kimpplanner.model.dto.Member;
import com.ssafy.kimpplanner.model.dto.SearchCondition;

@Mapper
public interface MemberDao {
	int insert(Member member);

	Member selectByEmail(@Param("email") String email);

	Member selectById(@Param("mno") int mno);

	/** 1:N JOIN — 회원 정보와 보유한 송금 계획 목록을 함께 조회 */
	Member selectDetail(@Param("email") String email);

	/** 동일 회원의 동시 계획 저장 시 겹침 검증을 직렬화하기 위한 행 잠금 (InnoDB FOR UPDATE) */
	Integer lockByMno(@Param("mno") int mno);

	int update(Member member);

	int updatePassword(@Param("email") String email, @Param("password") String password);

	int updateRefresh(@Param("email") String email, @Param("refresh") String refresh);

	int delete(@Param("mno") int mno);

	List<Member> searchAll();

	int getTotalCount(SearchCondition condition);

	List<Member> search(SearchCondition condition);
}
