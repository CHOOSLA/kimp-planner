package com.ssafy.kimpplanner.security;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.security.test.web.servlet.setup.SecurityMockMvcConfigurers.springSecurity;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;

import tools.jackson.databind.ObjectMapper;

@SpringBootTest
@Transactional
class SecurityAndRestIntegrationTest {

	@Autowired
	private WebApplicationContext wac;

	@Autowired
	private ObjectMapper objectMapper;

	private MockMvc mockMvc;

	@BeforeEach
	void setUp() {
		mockMvc = MockMvcBuilders.webAppContextSetup(wac).apply(springSecurity()).build();
	}

	@Test
	void fullJwtAuthPlanCrudOwnershipAndRoleHierarchyFlow() throws Exception {
		// 1. 공개 엔드포인트는 토큰 없이 통과
		mockMvc.perform(get("/api/v1/health"))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.max_concurrent").exists());

		mockMvc.perform(get("/api/v1/public/members/check-email").param("email", "alice@ssafy.com"))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.canUse").value(true));

		// 2. 보호 엔드포인트는 비인증·위조 토큰 차단
		mockMvc.perform(get("/api/v1/plans"))
				.andExpect(status().isUnauthorized())
				.andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

		mockMvc.perform(get("/api/v1/plans").header(HttpHeaders.AUTHORIZATION, "Bearer invalid.jwt.token"))
				.andExpect(status().isUnauthorized())
				.andExpect(jsonPath("$.code").value("TOKEN_ERROR"));

		// 3. 회원가입 및 중복 이메일 409
		String signupBody = objectMapper.writeValueAsString(Map.of(
				"name", "앨리스", "email", "alice@ssafy.com", "password", "pass1234"));
		mockMvc.perform(post("/api/v1/public/members").contentType(MediaType.APPLICATION_JSON).content(signupBody))
				.andExpect(status().isCreated())
				.andExpect(jsonPath("$.member.email").value("alice@ssafy.com"))
				.andExpect(jsonPath("$.member.password").doesNotExist());

		mockMvc.perform(post("/api/v1/public/members").contentType(MediaType.APPLICATION_JSON).content(signupBody))
				.andExpect(status().isConflict())
				.andExpect(jsonPath("$.code").value("EMAIL_DUPLICATE"));

		// 4. 로그인 실패(401) 및 성공(200)
		mockMvc.perform(post("/api/v1/auth/login")
				.contentType(MediaType.APPLICATION_FORM_URLENCODED)
				.param("email", "alice@ssafy.com")
				.param("password", "wrong"))
				.andExpect(status().isUnauthorized())
				.andExpect(jsonPath("$.code").value("AUTH_FAILED"));

		MvcResult loginRes = mockMvc.perform(post("/api/v1/auth/login")
				.contentType(MediaType.APPLICATION_FORM_URLENCODED)
				.param("email", "alice@ssafy.com")
				.param("password", "pass1234"))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.accessToken").isNotEmpty())
				.andExpect(jsonPath("$.refreshToken").isNotEmpty())
				.andReturn();

		@SuppressWarnings("unchecked")
		Map<String, Object> tokens = objectMapper.readValue(loginRes.getResponse().getContentAsString(), Map.class);
		String aliceAccess = (String) tokens.get("accessToken");
		String aliceRefresh = (String) tokens.get("refreshToken");

		// 5. Refresh Token 을 Access Token 으로 오용 시 차단
		mockMvc.perform(get("/api/v1/plans").header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceRefresh))
				.andExpect(status().isUnauthorized())
				.andExpect(jsonPath("$.code").value("TOKEN_ERROR"));

		// 6. 계획 생성, 동적 검색, 상세(N:1), 낙관적 잠금 충돌(409)
		String planBody = """
				{"title":"XRP 송금 계획","symbol":"xrp","direction":"to_foreign","amount_krw":3000000,
				 "plan_date":"2030-06-01","start_time":"14:00","end_time":"16:00","premium_pct":1.2,"memo":"테스트"}
				""";
		MvcResult createdRes = mockMvc.perform(post("/api/v1/plans")
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess)
				.contentType(MediaType.APPLICATION_JSON)
				.content(planBody))
				.andExpect(status().isCreated())
				.andExpect(jsonPath("$.plan.symbol").value("XRP"))
				.andExpect(jsonPath("$.plan.version").value(0))
				.andReturn();

		@SuppressWarnings("unchecked")
		Map<String, Object> createdMap = objectMapper.readValue(createdRes.getResponse().getContentAsString(), Map.class);
		@SuppressWarnings("unchecked")
		Number planIdNum = (Number) ((Map<String, Object>) createdMap.get("plan")).get("id");
		long planId = planIdNum.longValue();

		mockMvc.perform(get("/api/v1/plans/search")
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess)
				.param("symbol", "XRP")
				.param("keyword", "송금"))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.total_items").value(1))
				.andExpect(jsonPath("$.list[0].id").value(planId));

		mockMvc.perform(get("/api/v1/plans/{id}/detail", planId)
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.member.email").value("alice@ssafy.com"));

		mockMvc.perform(get("/api/v1/members/me").header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.member.plans[0].id").value(planId));

		// 수정 성공(version 0 -> 1) 후 같은 version 0 재수정 시 409 PLAN_CONFLICT
		String updateBody = """
				{"title":"XRP 송금 수정","symbol":"XRP","direction":"to_foreign","amount_krw":3500000,
				 "plan_date":"2030-06-01","start_time":"14:00","end_time":"16:00","premium_pct":1.2,"memo":"수정","version":0}
				""";
		mockMvc.perform(put("/api/v1/plans/{id}", planId)
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess)
				.contentType(MediaType.APPLICATION_JSON).content(updateBody))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.plan.version").value(1));

		mockMvc.perform(put("/api/v1/plans/{id}", planId)
				.header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess)
				.contentType(MediaType.APPLICATION_JSON).content(updateBody))
				.andExpect(status().isConflict())
				.andExpect(jsonPath("$.code").value("PLAN_CONFLICT"));

		// 7. 다른 일반 사용자(user@ssafy.com)는 앨리스의 계획에 접근 불가(403)
		MvcResult userLoginRes = mockMvc.perform(post("/api/v1/auth/login")
				.contentType(MediaType.APPLICATION_JSON)
				.content("{\"email\":\"user@ssafy.com\",\"password\":\"1234\"}"))
				.andExpect(status().isOk())
				.andReturn();
		@SuppressWarnings("unchecked")
		String userAccess = (String) objectMapper.readValue(userLoginRes.getResponse().getContentAsString(), Map.class)
				.get("accessToken");

		mockMvc.perform(get("/api/v1/plans/{id}", planId).header(HttpHeaders.AUTHORIZATION, "Bearer " + userAccess))
				.andExpect(status().isForbidden())
				.andExpect(jsonPath("$.code").value("FORBIDDEN"));

		// 8. RBAC: 일반 사용자는 전체 회원 목록 조회 403, 관리자는 200
		mockMvc.perform(get("/api/v1/members").header(HttpHeaders.AUTHORIZATION, "Bearer " + userAccess))
				.andExpect(status().isForbidden());

		MvcResult adminLoginRes = mockMvc.perform(post("/api/v1/auth/login")
				.contentType(MediaType.APPLICATION_FORM_URLENCODED)
				.param("email", "admin@ssafy.com")
				.param("password", "1234"))
				.andExpect(status().isOk())
				.andReturn();
		@SuppressWarnings("unchecked")
		String adminAccess = (String) objectMapper.readValue(adminLoginRes.getResponse().getContentAsString(), Map.class)
				.get("accessToken");

		mockMvc.perform(get("/api/v1/members").header(HttpHeaders.AUTHORIZATION, "Bearer " + adminAccess))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.page.total_items").isNumber());

		// 9. Refresh Token Rotation: 같은 초 내 갱신이어도 jti 로 고유 토큰 발급, 이전 토큰 재사용 차단
		MvcResult rotRes = mockMvc.perform(post("/api/v1/auth/refresh").header("Refresh-Token", aliceRefresh))
				.andExpect(status().isOk())
				.andExpect(jsonPath("$.accessToken").isNotEmpty())
				.andExpect(jsonPath("$.refreshToken").isNotEmpty())
				.andReturn();
		@SuppressWarnings("unchecked")
		String rotatedRefresh = (String) objectMapper.readValue(rotRes.getResponse().getContentAsString(), Map.class)
				.get("refreshToken");
		assertThat(rotatedRefresh).isNotEqualTo(aliceRefresh);

		mockMvc.perform(post("/api/v1/auth/refresh").header("Refresh-Token", aliceRefresh))
				.andExpect(status().isUnauthorized())
				.andExpect(jsonPath("$.code").value("TOKEN_ERROR"));

		// 10. 로그아웃 후 Refresh Token 폐기 확인
		mockMvc.perform(post("/api/v1/auth/logout").header("Refresh-Token", rotatedRefresh))
				.andExpect(status().isOk());

		mockMvc.perform(post("/api/v1/auth/refresh").header("Refresh-Token", rotatedRefresh))
				.andExpect(status().isUnauthorized());

		// 11. 계획 삭제
		mockMvc.perform(delete("/api/v1/plans/{id}", planId).header(HttpHeaders.AUTHORIZATION, "Bearer " + aliceAccess))
				.andExpect(status().isNoContent());
	}
}
