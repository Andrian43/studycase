import streamlit as st
import pandas as pd
import plotly.express as px
import sqlalchemy
import openai  

st.set_page_config(
    page_title="Talent Match Intelligence (Advanced)",
    page_icon="🚀",
    layout="wide"
)

# 1. Kredensial Database Supabase (Postgres)
DB_URL = "postgresql://postgres:supacasper1298@db.jjhmxqbkfzmeeudeqogu.supabase.co:5432/postgres"

OPENAI_API_KEY = "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" 
openai.api_key = OPENAI_API_KEY

@st.cache_resource(ttl=600)  
def get_db_engine():
    """Membuat dan mengembalikan koneksi engine SQLAlchemy."""
    try:
        engine = sqlalchemy.create_engine(DB_URL)
        return engine
    except Exception as e:
        st.error(f"Error koneksi database: {e}")
        return None

def get_parameterized_sql_query(benchmark_ids_list):
    """
    Membuat string SQL lengkap yang sudah diparameterisasi
    berdasarkan daftar ID benchmark yang diinput pengguna.
    """
    
    # Memformat daftar ID menjadi tuple string yang valid untuk SQL
    if not benchmark_ids_list:
        return "('')"
        
    id_tuple_string = tuple(benchmark_ids_list)
    if len(benchmark_ids_list) == 1:
        # Perlu koma di belakang untuk tuple 1 item di SQL
        id_tuple_string = f"('{benchmark_ids_list[0]}')"
    
    # Ini adalah query SQL LENGKAP Anda dari Step 2,
    sql_query = f"""
    WITH
    -- Benchmark employees (dinamis dari input pengguna)
    benchmark_ids AS (
      SELECT DISTINCT employee_id
      FROM performance_yearly
      WHERE employee_id IN {id_tuple_string}
    ),

    -- Employee × Talent Variable
    employee_tv AS (
      SELECT employee_id, 'Pauli' AS tv_name, pauli::text AS user_score, TRUE AS is_numeric FROM profiles_psych WHERE pauli IS NOT NULL
      UNION ALL
      SELECT employee_id, 'MBTI' AS tv_name, mbti::text AS user_score, FALSE AS is_numeric FROM profiles_psych WHERE mbti IS NOT NULL
      UNION ALL
      SELECT employee_id, 'IQ' AS tv_name, iq::text AS user_score, TRUE AS is_numeric FROM profiles_psych WHERE iq IS NOT NULL
      UNION ALL
      SELECT employee_id, 'GTQ' AS tv_name, gtq::text AS user_score, TRUE AS is_numeric FROM profiles_psych WHERE gtq IS NOT NULL
      UNION ALL
      SELECT employee_id, 'TIKI' AS tv_name, tiki::text AS user_score, TRUE AS is_numeric FROM profiles_psych WHERE tiki IS NOT NULL
    ),

    -- Hitung baseline (median untuk numerik, mode untuk kategorikal)
    tv_baseline AS (
      SELECT tv_name,
             PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY user_score::numeric)::text AS baseline_score,
             TRUE AS is_numeric
      FROM employee_tv
      WHERE is_numeric AND employee_id IN (SELECT employee_id FROM benchmark_ids)
      GROUP BY tv_name

      UNION ALL

      SELECT tv_name,
             MODE() WITHIN GROUP (ORDER BY user_score)::text AS baseline_score,
             FALSE AS is_numeric
      FROM employee_tv
      WHERE NOT is_numeric AND employee_id IN (SELECT employee_id FROM benchmark_ids)
      GROUP BY tv_name
    ),

    -- Hitung TV match rate
    tv_match AS (
      SELECT
        e.employee_id,
        t.tgv_name,
        e.tv_name,
        b.baseline_score,
        e.user_score,
        CASE
          WHEN t.is_numeric THEN
            ROUND(
              CASE
                WHEN b.baseline_score::numeric = 0 THEN NULL
                WHEN t.lower_is_better THEN ((2 * b.baseline_score::numeric - e.user_score::numeric) / b.baseline_score::numeric) * 100
                ELSE (e.user_score::numeric / b.baseline_score::numeric) * 100
              END, 2
            )
          ELSE
            CASE WHEN e.user_score = b.baseline_score THEN 100 ELSE 0 END
        END AS tv_match_rate
      FROM employee_tv e
      JOIN tv_tgv t USING (tv_name)
      LEFT JOIN tv_baseline b USING (tv_name)
    ),

    -- Hitung TGV match rate (rata-rata tiap grup kompetensi)
    tgv_match AS (
      SELECT employee_id, tgv_name, ROUND(AVG(tv_match_rate), 2) AS tgv_match_rate
      FROM tv_match
      GROUP BY employee_id, tgv_name
    ),

    -- Hitung final match rate (rata-rata semua TGV)
    final_match AS (
      SELECT employee_id, ROUND(AVG(tgv_match_rate), 2) AS final_match_rate
      FROM tgv_match
      GROUP BY employee_id
    )

    -- Output akhir sesuai format brief
    SELECT
      e.employee_id AS employee_id,
      d.name AS directorate,
      p.name AS role,         
      emp.grade_id AS grade,
      t.tgv_name AS tgv_name,
      e.tv_name AS tv_name,
      b.baseline_score AS baseline_score,
      e.user_score AS user_score,
      e.tv_match_rate AS tv_match_rate,
      t.tgv_match_rate AS tgv_match_rate,
      f.final_match_rate AS final_match_rate
    FROM tv_match e
    LEFT JOIN tgv_match t
      ON e.employee_id = t.employee_id AND e.tgv_name = t.tgv_name
    LEFT JOIN final_match f
      ON e.employee_id = f.employee_id
    LEFT JOIN employees emp
      ON e.employee_id = emp.employee_id
    LEFT JOIN dim_positions p
      ON emp.position_id = p.position_id
    LEFT JOIN dim_directorates d
      ON emp.directorate_id = d.directorate_id
    LEFT JOIN tv_baseline b
      ON b.tv_name = e.tv_name
    ORDER BY f.final_match_rate DESC NULLS LAST, e.employee_id;
    """
    return sql_query

@st.cache_data(ttl=600) 
def run_sql_query(_engine, benchmark_ids_list): 
    """Menjalankan query SQL dinamis ke database."""
    if not benchmark_ids_list:
        return pd.DataFrame() 
        
    sql = get_parameterized_sql_query(benchmark_ids_list)
    try:
        with _engine.connect() as conn:
            df = pd.read_sql(sql, conn)
            return df
    except Exception as e:
        st.error(f"Error saat menjalankan SQL: {e}")
        return pd.DataFrame()

@st.cache_data(ttl=600) 
def generate_ai_profile(role_name, job_level, role_purpose, df_baseline_scores):
    """Memanggil API OpenAI (LLM) untuk membuat profil pekerjaan."""
    
    # Ubah data baseline menjadi string
    baseline_str = "\n".join([
        f"- {row['tgv_name']} / {row['tv_name']}: {row['baseline_score']}"
        for _, row in df_baseline_scores.iterrows()
    ])

    # Buat prompt yang detail untuk LLM
    prompt = f"""
    Anda adalah seorang AI HR Strategist.
    Buatlah profil pekerjaan (job profile) yang profesional untuk peran baru berdasarkan data berikut.
    
    Data Input:
    - Nama Role: {role_name}
    - Level Pekerjaan: {job_level}
    - Tujuan Role: {role_purpose}
    
    Data Benchmark Kinerja Tinggi (Berdasarkan analisis karyawan sukses di peran serupa):
    {baseline_str}
    """
    try:
        response = openai.chat.completions.create(
            model="gpt-3.5-turbo", 
            messages=[
                {"role": "system", "content": "You are a professional AI HR Strategist."},
                {"role": "user", "content": prompt}
            ]
        )
        return response.choices[0].message.content
    except Exception as e:
        st.error(f"Error saat memanggil API OpenAI: {e}")
        st.warning("Pastikan Anda telah memasukkan API Key OpenAI yang valid di bagian atas kode.")
        return "Gagal menghasilkan profil AI."

st.title("🚀 AI Talent Match Dashboard (Advanced)")
st.markdown("Aplikasi ini terhubung langsung ke database untuk menghasilkan insight secara *real-time*.")

st.header("1. Buat Profil Pekerjaan Baru", divider="blue")
st.markdown("Masukkan detail untuk peran yang ingin Anda analisis. Ini akan menjalankan ulang query SQL dan memanggil AI.")

# Layout input
col_input1, col_input2 = st.columns(2)
with col_input1:
    in_role_name = st.text_input("Nama Role", "Data Analyst")
    in_job_level = st.text_input("Job Level", "Middle")
    in_role_purpose = st.text_area("Tujuan Role", "Menganalisis data untuk menemukan insight bisnis dan mendukung pengambilan keputusan.")

with col_input2:
    in_benchmark_ids = st.text_area(
        "Benchmark Employee IDs", 
        "EMP100089, EMP100199, EMP101405",
        help="Masukkan Employee ID yang ingin dijadikan benchmark (rating 5), dipisahkan koma."
    )

# Tombol untuk menjalankan proses
if st.button("SUBMIT & GENERATE REPORT", type="primary"):
    
    # Validasi & proses input benchmark IDs
    benchmark_ids_list = [id.strip() for id in in_benchmark_ids.split(',') if id.strip()]
    
    if not benchmark_ids_list:
        st.error("Harap masukkan setidaknya satu Benchmark Employee ID.")
    else:
        st.success(f"Memproses laporan untuk '{in_role_name}' menggunakan {len(benchmark_ids_list)} benchmark karyawan...")
        
        # Inisialisasi koneksi DB
        db_engine = get_db_engine()
        
        if db_engine:
            with st.spinner("Menjalankan query SQL dinamis ke database..."):
                # Memanggil fungsi yang sudah diperbaiki
                df_results = run_sql_query(db_engine, benchmark_ids_list)
            
            if not df_results.empty:
                st.markdown("---")
                st.header("2. Output: Profil Pekerjaan (AI-Generated)", divider="blue")
                
                # Ambil data baseline unik dari hasil query
                df_baseline = df_results.drop_duplicates(subset=['tv_name'])[['tgv_name', 'tv_name', 'baseline_score']]
                
                with st.spinner("Memanggil AI (LLM) untuk menghasilkan profil..."):
                    ai_profile = generate_ai_profile(in_role_name, in_job_level, in_role_purpose, df_baseline)
                
                st.markdown(ai_profile) 
                
                st.markdown("---")
                st.header("3. Output: Peringkat Talent (Talent Ranking)", divider="blue")
                
                st.markdown("Daftar karyawan yang paling cocok (match) dengan profil benchmark yang baru Anda tentukan.")
                df_ranked_list = df_results.drop_duplicates(subset=['employee_id'])
                st.dataframe(
                    df_ranked_list[['employee_id', 'directorate', 'role', 'grade', 'final_match_rate']],
                    use_container_width=True,
                    hide_index=True
                )
                
                st.markdown("---")
                st.header("4. Output: Visualisasi Dashboard", divider="blue")
                
                col_viz1, col_viz2 = st.columns(2)
                
                with col_viz1:
                    # Visualisasi 1: Distribusi Final Match Rate
                    st.markdown("#### Distribusi Skor Kecocokan")
                    fig_hist = px.histogram(
                        df_ranked_list,
                        x='final_match_rate',
                        nbins=30,
                        title="Distribusi 'Final Match Rate' Karyawan"
                    )
                    fig_hist.update_layout(yaxis_title="Jumlah Karyawan", xaxis_title="Final Match Rate (%)")
                    st.plotly_chart(fig_hist, use_container_width=True)

                with col_viz2:
                    # Visualisasi 2: Rata-rata TGV Match Rate
                    st.markdown("#### Rata-rata Skor per Grup Kompetensi (TGV)")
                    df_avg_tgv = df_results.groupby('tgv_name')['tgv_match_rate'].mean().reset_index()
                    fig_bar_tgv = px.bar(
                        df_avg_tgv.sort_values('tgv_match_rate', ascending=False),
                        x='tgv_name',
                        y='tgv_match_rate',
                        title="Rata-rata Skor TGV (Kekuatan & Kelemahan)"
                    )
                    fig_bar_tgv.update_layout(yaxis_title="Rata-rata TGV Match Rate (%)", xaxis_title="Grup Kompetensi (TGV)")
                    st.plotly_chart(fig_bar_tgv, use_container_width=True)

            else:
                st.error("Query SQL berhasil, namun tidak mengembalikan data. Periksa kembali ID benchmark atau koneksi database Anda.")
else:
    st.info("Masukkan parameter di atas dan klik 'Submit' untuk menjalankan analisis.")