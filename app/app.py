import pandas as pd
import plotly.express as px
import streamlit as st
import gspread
from google.oauth2.service_account import Credentials
from gspread_dataframe import set_with_dataframe
import google.generativeai as genai
from datetime import datetime

# ------------------------------
# Configuration
# ------------------------------
SPREADSHEET_NAME = "grafica"
WORKSHEET_NAME = "DATA"
# The collaborators sheet is in the SAME spreadsheet, just a different worksheet name
SPREADSHEET_COLABORADORES = "grafica" 
WORKSHEET_COLABORADORES = "COLABORADORES"

# ------------------------------
# Page Configuration
# ------------------------------
st.set_page_config(page_title="Mapa de Talento (gspread)", layout="wide")
st.title("Mapa de Talento (conectado a Google Sheets)")
st.caption("Los datos se leen desde Google Sheets. Edita la tabla y guarda los cambios con el botón.")

# ------------------------------
# Google Sheets Connection (using gspread)
# ------------------------------
@st.cache_resource(ttl=300)
def connect_to_gsheets():
    """Establishes a connection to Google Sheets using gspread."""
    try:
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
        gc = gspread.authorize(creds)
        return gc
    except Exception as e:
        st.error(f"No se pudo conectar a Google Sheets. Verifica tus credenciales en secrets.toml. Error: {e}")
        return None

gc = connect_to_gsheets()

# Configure Gemini API
genai.configure(api_key=st.secrets["gemini"]["api_key"])

# ------------------------------
# Data Loading
# ------------------------------
@st.cache_data(ttl=60)
def load_data(spreadsheet_name, worksheet_name, expected_cols=None):
    """Carga datos desde la hoja de cálculo especificada."""
    if gc is None:
        st.error("La conexión con Google Sheets no está disponible.")
        return None

    try:
        spreadsheet = gc.open(spreadsheet_name)
        worksheet = spreadsheet.worksheet(worksheet_name)
        df = pd.DataFrame(worksheet.get_all_records())
        df.dropna(how="all", inplace=True)
        
        if expected_cols:
            for col in expected_cols:
                if col not in df.columns:
                    df[col] = None
            
            if "ID_Evaluacion" in expected_cols:
                df['ID_Evaluacion'] = pd.to_numeric(df['ID_Evaluacion'], errors='coerce')
                df['Puntuacion'] = pd.to_numeric(df['Puntuacion'], errors='coerce')
                df['Fecha_Evaluacion'] = pd.to_datetime(df['Fecha_Evaluacion'], errors='coerce')

        return df

    except gspread.exceptions.SpreadsheetNotFound:
        st.error(f"No se encontró el archivo de Google Sheets llamado '{spreadsheet_name}'.")
        return None
    except gspread.exceptions.WorksheetNotFound:
        st.error(f"En el archivo '{spreadsheet_name}', no se encontró la pestaña llamada '{worksheet_name}'.")
        return None
    except Exception as e:
        st.error(f"Ocurrió un error al leer la hoja de cálculo: {e}")
        return None

# Load DATA sheet
expected_cols_data = [
    "ID_Evaluacion", "Fecha_Evaluacion", "Colaborador", "Departamento",
    "Evaluador", "Criterio", "Categoria", "Puntuacion", "Comentarios"
]
df_original = load_data(spreadsheet_name=SPREADSHEET_NAME, worksheet_name=WORKSHEET_NAME, expected_cols=expected_cols_data)

if 'df' not in st.session_state or df_original is not None:
    st.session_state.df = df_original.copy() if df_original is not None else pd.DataFrame()

# Load COLABORADORES sheet
expected_cols_colaboradores = ["Colaborador", "Puesto", "Descripcion-md", "Update Descripcion"]
df_colaboradores_original = load_data(spreadsheet_name=SPREADSHEET_COLABORADORES, worksheet_name=WORKSHEET_COLABORADORES, expected_cols=expected_cols_colaboradores)

if 'df_colaboradores' not in st.session_state or df_colaboradores_original is not None:
    st.session_state.df_colaboradores = df_colaboradores_original.copy() if df_colaboradores_original is not None else pd.DataFrame()

# ------------------------------
# Data Editor for main data
# ------------------------------
st.subheader("1) Captura de datos de Evaluaciones")
col_config = {
    "ID_Evaluacion": st.column_config.NumberColumn(label="ID", required=True),
    "Fecha_Evaluacion": st.column_config.DateColumn(label="Fecha", format="YYYY-MM-DD"),
    "Colaborador": st.column_config.TextColumn(required=True),
    "Categoria": st.column_config.SelectboxColumn(options=["Aptitud", "Actitud"], required=True),
    "Puntuacion": st.column_config.NumberColumn(min_value=0, max_value=100, step=1),
    "Comentarios": st.column_config.TextColumn(width="large"),
}

df_edit = st.data_editor(
    st.session_state.df,
    num_rows="dynamic",
    use_container_width=True,
    column_config=col_config,
    key="data_editor"
)

if st.button("💾 Guardar Cambios en Hoja de Evaluaciones"):
    if gc is None:
        st.error("No se puede guardar porque no hay conexión a Google Sheets.")
    else:
        try:
            spreadsheet = gc.open(SPREADSHEET_NAME)
            worksheet = spreadsheet.worksheet(WORKSHEET_NAME)
            worksheet.clear()
            set_with_dataframe(worksheet, df_edit, include_index=False, include_column_header=True)
            st.success("¡Datos de evaluaciones guardados con éxito!")
            st.cache_data.clear()
            st.cache_resource.clear()
            st.rerun()
        except Exception as e:
            st.error(f"No se pudo guardar en Google Sheets. Error: {e}")

# --- Sidebar & Visualization --- 
st.sidebar.header("Parámetros de Visualización")
umbral_x = st.sidebar.number_input("Umbral X (Aptitudes)", 0, 100, 70, 1)
umbral_y = st.sidebar.number_input("Umbral Y (Actitudes)", 0, 100, 70, 1)
show_labels = st.sidebar.checkbox("Mostrar nombres", value=True)
point_size = st.sidebar.slider("Tamaño de punto", 6, 24, 12)

# Department Filter
filtered_df = df_edit.copy()
if "Departamento" in filtered_df.columns:
    departamentos = sorted([d for d in filtered_df["Departamento"].dropna().unique() if str(d).strip()])
    if departamentos:
        selected_deps = st.sidebar.multiselect("Filtrar por Departamento", options=departamentos, default=departamentos)
        filtered_df = filtered_df[filtered_df["Departamento"].isin(selected_deps)]

# Puesto Filter
if 'df_colaboradores' in st.session_state and not st.session_state.df_colaboradores.empty and "Puesto" in st.session_state.df_colaboradores.columns:
    puestos = sorted([p for p in st.session_state.df_colaboradores["Puesto"].dropna().unique() if str(p).strip()])
    if puestos:
        selected_puestos = st.sidebar.multiselect("Filtrar por Puesto", options=puestos, default=puestos)
        
        # Find the collaborators that have the selected puestos
        selected_colaboradores_by_puesto = st.session_state.df_colaboradores[
            st.session_state.df_colaboradores["Puesto"].isin(selected_puestos)
        ]["Colaborador"].unique()

        # Apply this filter to the main dataframe
        filtered_df = filtered_df[filtered_df["Colaborador"].isin(selected_colaboradores_by_puesto)]

# --- Display Filtered Data ---
st.subheader("Vista de Datos Filtrados")
st.info("Esta tabla muestra los datos que coinciden con los filtros seleccionados en la barra lateral.")
st.dataframe(filtered_df)

if not filtered_df.empty:
    st.subheader("2) Visualización de Talento")
    df_valid = filtered_df[filtered_df["Categoria"].isin(["Aptitud", "Actitud"])].copy()
    
    if not df_valid.empty:
        prom = df_valid.groupby(["Colaborador", "Categoria"])["Puntuacion"].mean().unstack().reset_index()
        for col in ["Aptitud", "Actitud"]: 
            if col not in prom.columns: prom[col] = pd.NA

        prom["X_centrado"] = prom["Aptitud"].astype(float) - umbral_x
        prom["Y_centrado"] = prom["Actitud"].astype(float) - umbral_y

        def cuadrante(row):
            if pd.isna(row["X_centrado"]) or pd.isna(row["Y_centrado"]): return "Incompleto"
            if row["X_centrado"] >= 0 and row["Y_centrado"] >= 0: return "Alto-Alto"
            if row["X_centrado"] >= 0 and row["Y_centrado"] < 0: return "Alto-Bajo"
            if row["X_centrado"] < 0 and row["Y_centrado"] >= 0: return "Bajo-Alto"
            return "Bajo-Bajo"
        prom["Cuadrante"] = prom.apply(cuadrante, axis=1)

        fig = px.scatter(
            prom, x="X_centrado", y="Y_centrado", color="Cuadrante",
            color_discrete_map={"Alto-Alto":"#2ecc71", "Alto-Bajo":"#f1c40f", "Bajo-Alto":"#3498db", "Bajo-Bajo":"#e74c3c", "Incompleto":"#7f8c8d"},
            hover_data={"Colaborador": True, "Aptitud": ":.1f", "Actitud": ":.1f", "X_centrado": False, "Y_centrado": False},
            text="Colaborador" if show_labels else None,
        )
        fig.add_hline(y=0)
        fig.add_vline(x=0)
        fig.update_traces(marker=dict(size=point_size), textposition="top center")
        fig.update_layout(xaxis_title=f"Aptitudes (Centrado en {umbral_x})", yaxis_title=f"Actitudes (Centrado en {umbral_y})", height=600)
        st.plotly_chart(fig, use_container_width=True)

# --- Collaborator Detail View ---
st.header("3) Información del Colaborador")
colaboradores_disponibles = sorted(df_edit["Colaborador"].dropna().unique())
selected_colaborador = st.selectbox(
    "Selecciona un colaborador para ver sus detalles",
    options=[""] + colaboradores_disponibles,
    index=0,
)

if selected_colaborador:
    st.subheader(f"Detalles de: {selected_colaborador}")
    info_colaborador_df = df_edit[df_edit["Colaborador"] == selected_colaborador]
    
    if not info_colaborador_df.empty:
        aptitud_prom = info_colaborador_df[info_colaborador_df['Categoria'] == 'Aptitud']['Puntuacion'].mean()
        actitud_prom = info_colaborador_df[info_colaborador_df['Categoria'] == 'Actitud']['Puntuacion'].mean()
        st.metric(label="Promedio Aptitud", value=f"{aptitud_prom:.1f}" if pd.notna(aptitud_prom) else "N/A")
        st.metric(label="Promedio Actitud", value=f"{actitud_prom:.1f}" if pd.notna(actitud_prom) else "N/A")

        st.subheader("Resumen de Desempeño")
        colab_info = None
        if 'df_colaboradores' in st.session_state and not st.session_state.df_colaboradores.empty:
            colab_df = st.session_state.df_colaboradores
            colab_info_rows = colab_df[colab_df["Colaborador"] == selected_colaborador]
            if not colab_info_rows.empty:
                colab_info = colab_info_rows.iloc[0]

        if colab_info is not None and pd.notna(colab_info["Descripcion-md"]) and colab_info["Descripcion-md"].strip():
            st.info("Resumen existente (cargado desde la hoja 'colaboradores'):")
            st.markdown(colab_info["Descripcion-md"])
            if pd.notna(colab_info["Update Descripcion"]):
                st.caption(f"Última actualización: {colab_info['Update Descripcion']}")
        else:
            st.info("Este colaborador aún no tiene un resumen de desempeño guardado.")

        if st.button("Generar / Actualizar Resumen con Gemini"):
            comments_list = [str(c).strip() for c in info_colaborador_df["Comentarios"].dropna() if str(c).strip()]
            if not comments_list:
                st.warning("Este colaborador no tiene comentarios para resumir.")
            else:
                try:
                    model = genai.GenerativeModel("models/gemini-1.5-flash-latest")
                    eval_details = []
                    for _, row in info_colaborador_df.iterrows():
                        detail = f"Criterio: {row.get('Criterio', 'N/A')}, Categoría: {row.get('Categoria', 'N/A')}, Puntuación: {row.get('Puntuacion', 'N/A')}"
                        if row.get("Comentarios") and str(row.get("Comentarios")).strip():
                            detail += f", Comentario: {str(row.get('Comentarios')).strip()}"
                        eval_details.append(detail)
                    all_details_str = "\n".join(eval_details)
                    prompt = f'''SYSTEM[ERES UN EXPERTO EN RH, ESPCIALIZADO EN COMPORTAMIENTO HUMANO] Analiza las siguientes evaluaciones de desempeño para un colaborador y genera un resumen formato markdown conciso en forma de bullets (max 5, de ser necesario puedes mezclar los que partenezcan al mismo) tiene que de manera obligatoria tener las 2 secciones de sus fortalezas y áreas de mejora. Evita frases introductorias como "Eres un experto en recursos humanos" o "Como experto". Ve directo al grano en el resumen del desempeño.\n\nDetalles de las evaluaciones:\n{all_details_str}\n'''

                    with st.spinner("Generando resumen... esto puede tardar un momento."):
                        response = model.generate_content(prompt)
                        generated_summary = response.text
                    
                    st.success("Nuevo resumen generado:")
                    st.markdown(generated_summary)

                    with st.spinner("Guardando resumen en la hoja 'colaboradores'..."):
                        if 'df_colaboradores' not in st.session_state or st.session_state.df_colaboradores.empty:
                            st.error("La hoja de 'colaboradores' no está cargada. No se puede guardar.")
                        else:
                            colab_idx_list = st.session_state.df_colaboradores.index[st.session_state.df_colaboradores['Colaborador'] == selected_colaborador].tolist()
                            if colab_idx_list:
                                colab_idx = colab_idx_list[0]
                                st.session_state.df_colaboradores.loc[colab_idx, "Descripcion-md"] = generated_summary
                                st.session_state.df_colaboradores.loc[colab_idx, "Update Descripcion"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                
                                if gc:
                                    spreadsheet = gc.open(SPREADSHEET_COLABORADORES)
                                    worksheet = spreadsheet.worksheet(WORKSHEET_COLABORADORES)
                                    set_with_dataframe(worksheet, st.session_state.df_colaboradores, include_index=False, include_column_header=True)
                                    st.success("¡Resumen guardado con éxito en Google Sheets!")
                                    st.rerun() # Rerun to show the saved summary immediately
                                else:
                                    st.error("No hay conexión a Google Sheets. No se pudo guardar.")
                            else:
                                st.warning(f"No se encontró al colaborador '{selected_colaborador}' en la hoja 'colaboradores' para guardar. Puede que necesites añadirlo primero.")

                except Exception as e:
                    st.error(f"Ocurrió un error durante la generación o guardado: {e}")
    else:
        st.write("No se encontraron datos de evaluación para este colaborador.")
