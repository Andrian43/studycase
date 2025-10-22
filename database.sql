-- WARNING: This schema is for context only and is not meant to be run.
-- Table order and constraints may not be valid for execution.

CREATE TABLE public.dim_directorates (
  directorate_id bigint NOT NULL,
  name text,
  CONSTRAINT dim_directorates_pkey PRIMARY KEY (directorate_id)
);
CREATE TABLE public.dim_positions (
  position_id bigint NOT NULL,
  name text,
  CONSTRAINT dim_positions_pkey PRIMARY KEY (position_id)
);
CREATE TABLE public.employees (
  employee_id text NOT NULL,
  fullname text,
  nip bigint,
  company_id bigint,
  area_id bigint,
  position_id bigint,
  department_id bigint,
  division_id bigint,
  directorate_id bigint,
  grade_id bigint,
  education_id bigint,
  major_id bigint,
  years_of_service_months bigint,
  CONSTRAINT employees_pkey PRIMARY KEY (employee_id)
);
CREATE TABLE public.performance_yearly (
  employee_id text NOT NULL,
  rating numeric,
  year bigint NOT NULL,
  CONSTRAINT performance_yearly_pkey PRIMARY KEY (employee_id, year),
  CONSTRAINT performance_yearly_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employees(employee_id)
);
CREATE TABLE public.profiles_psych (
  employee_id text NOT NULL,
  pauli numeric,
  faxtor numeric,
  disc text,
  disc_word text,
  mbti text,
  iq numeric,
  gtq numeric,
  tiki numeric,
  CONSTRAINT profiles_psych_pkey PRIMARY KEY (employee_id),
  CONSTRAINT profiles_psych_employee_id_fkey FOREIGN KEY (employee_id) REFERENCES public.employees(employee_id)
);
CREATE TABLE public.talent_benchmarks (
  job_vacancy_id text NOT NULL,
  role_name text,
  job_level text,
  role_purpose text,
  selected_ids ARRAY,
  created_at timestamp with time zone DEFAULT now(),
  CONSTRAINT talent_benchmarks_pkey PRIMARY KEY (job_vacancy_id)
);
CREATE TABLE public.tv_tgv (
  tv_name text NOT NULL,
  tgv_name text NOT NULL,
  source_table text NOT NULL,
  source_column text NOT NULL,
  is_numeric boolean DEFAULT true,
  lower_is_better boolean DEFAULT false,
  tv_weight numeric DEFAULT 1,
  CONSTRAINT tv_tgv_pkey PRIMARY KEY (tv_name)
);