import io
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Ejes de Schwartz – Colaboradores", layout="wide")

# ------------------------------
# Datos de ejemplo (editable)
# ------------------------------
EJEMPLO = pd.DataFrame(
    [
        {"Colaborador": "Ana", "Criterio": "Calidad", "Categoria": "Aptitud", "Puntuacion": 85, "Departamento": "Ops"},
        {"Colaborador": "Ana", "Criterio": "Colaboración", "Categoria": "Actitud", "Puntuacion": 90, "Departamento": "Ops"},
        {"Colaborador": "Luis", "Criterio": "Velocidad", "Categoria": "Aptitud", "Puntuacion": 72, "Departamento": "TI"},
        {"Colaborador": "Luis", "Criterio": "Comunicación", "Categoria": "Actitud", "Puntuacion": 65, "Departamento": "TI"},
        {"Colaborador": "María", "Criterio": "Precisión", "Categoria": "Aptitud", "Puntuacion": 60, "Departamento": "Ops"},
        {"Colaborador": "María", "Criterio": "Servicio", "Categoria": "Actitud", "Puntuacion": 80, "Departamento": "Ops"},
        {"Colaborador": "Jorge", "Criterio": "Análisis", "Categoria": "Aptitud", "Puntuacion": 95, "Departamento": "Finanzas"},
        {"Colaborador": "Jorge", "Criterio": "Liderazgo", "Categoria": "Actitud", "Puntuacion": 55, "Departamento": "Finanzas"},
    ]
)

st.title("Mapa de Talento (estilo ejes de Schwartz)")
st.caption("Captura tus datos abajo, ajusta los umbrales y obtén el gráfico automáticamente.")

with st.expander("📄 Instrucciones de uso", expanded=False):
    st.markdown(
        """
- **Edita la tabla** directamente (puedes agregar/eliminar filas).
- **Categoria** debe ser **Aptitud** o **Actitud**.
- Ajusta **Umbral X (Aptitudes)** y **Umbral Y (Actitudes)**.
- (Opcional) Filtra por **Departamento** si esa columna existe.
- Activa **Etiquetas** para ver nombres sobre los puntos.
- Exporta **PNG/PDF** del gráfico y **CSV** de promedios.
        """
    )

# Estado inicial de la tabla editable
if "df" not in st.session_state:
    st.session_state.df = EJEMPLO.copy()

# Configuración de editores para la tabla
col_config = {
    "Colaborador": st.column_config.TextColumn(required=True),
    "Criterio": st.column_config.TextColumn(help="Nombre del criterio evaluado"),
    "Categoria": st.column_config.SelectboxColumn(
        options=["Aptitud", "Actitud"],
        required=True,
        help="Debe ser Aptitud o Actitud"
    ),
    "Puntuacion": st.column_config.NumberColumn(
        min_value=0, max_value=100, step=1,
        help="0 a 100"
    ),
    # Departamento es opcional; si no lo usas, déjalo vacío o borra la columna
    "Departamento": st.column_config.TextColumn(help="Opcional (para filtrar)")
}

st.subheader("1) Captura de datos")
df_edit = st.data_editor(
    st.session_state.df,
    num_rows="dynamic",
    use_container_width=True,
    column_config=col_config
)
st.session_state.df = df_edit

# ------------------------------
# Controles laterales
# ------------------------------
st.sidebar.header("Parámetros")
umbral_x = st.sidebar.number_input("Umbral X (Aptitudes)", min_value=0, max_value=100, value=70, step=1)
umbral_y = st.sidebar.number_input("Umbral Y (Actitudes)", min_value=0, max_value=100, value=70, step=1)
show_labels = st.sidebar.checkbox("Mostrar etiquetas (nombres)", value=True)
point_size = st.sidebar.slider("Tamaño de punto", min_value=6, max_value=24, value=12)

# Filtro por Departamento (si la columna existe y tiene valores)
filtered_df = df_edit.copy()
if "Departamento" in filtered_df.columns:
    departamentos = sorted([d for d in filtered_df["Departamento"].dropna().unique() if str(d).strip() != ""])
    if departamentos:
        selected_deps = st.sidebar.multiselect("Filtrar por Departamento", options=departamentos, default=departamentos)
        filtered_df = filtered_df[filtered_df["Departamento"].isin(selected_deps)]

# ------------------------------
# Procesamiento
# ------------------------------
# Validación mínima
valid_cats = {"Aptitud", "Actitud"}
bad_rows = filtered_df[~filtered_df["Categoria"].isin(valid_cats)]
if not bad_rows.empty:
    st.warning("Hay filas con **Categoria** no válida. Debe ser 'Aptitud' o 'Actitud'. Esas filas se ignorarán en los cálculos.")

df_valid = filtered_df[filtered_df["Categoria"].isin(valid_cats)].copy()

# Promedios por Colaborador y Categoria
if df_valid.empty:
    st.info("Agrega datos válidos para calcular promedios.")
    st.stop()

prom = (
    df_valid.groupby(["Colaborador", "Categoria"], dropna=False)["Puntuacion"]
    .mean()
    .reset_index()
    .pivot(index="Colaborador", columns="Categoria", values="Puntuacion")
    .reset_index()
)

# Asegurar columnas
for col in ["Aptitud", "Actitud"]:
    if col not in prom.columns:
        prom[col] = pd.NA

# Calcula centrado
prom["X_centrado"] = prom["Aptitud"].astype(float) - umbral_x
prom["Y_centrado"] = prom["Actitud"].astype(float) - umbral_y

# Cuadrante y color
def cuadrante(row):
    x, y = row["X_centrado"], row["Y_centrado"]
    if pd.isna(x) or pd.isna(y):
        return "Incompleto"
    if x >= 0 and y >= 0:
        return "Alto-Alto"
    if x >= 0 and y < 0:
        return "Alto-Bajo"
    if x < 0 and y >= 0:
        return "Bajo-Alto"
    return "Bajo-Bajo"

prom["Cuadrante"] = prom.apply(cuadrante, axis=1)

color_map = {
    "Alto-Alto": "#2ecc71",  # verde
    "Alto-Bajo": "#f1c40f",  # amarillo
    "Bajo-Alto": "#3498db",  # azul
    "Bajo-Bajo": "#e74c3c",  # rojo
    "Incompleto": "#7f8c8d"  # gris
}

# ------------------------------
# Visualización
# ------------------------------
st.subheader("2) Visualización (Ejes centrados)")

# Nota: algunas personas pueden no tener ambas categorías; mostramos igual pero marcamos 'Incompleto'
fig = px.scatter(
    prom,
    x="X_centrado",
    y="Y_centrado",
    color="Cuadrante",
    color_discrete_map=color_map,
    hover_data={
        "Colaborador": True,
        "Aptitud": ":.1f",
        "Actitud": ":.1f",
        "X_centrado": ":.1f",
        "Y_centrado": ":.1f",
        "Cuadrante": True
    },
    text="Colaborador" if show_labels else None,
)

# Ejes que cruzan en 0,0
fig.add_hline(y=0, line_width=2)
fig.add_vline(x=0, line_width=2)

fig.update_traces(marker=dict(size=point_size), textposition="top center")
fig.update_layout(
    xaxis_title=f"X_centrado = Promedio Aptitudes - {umbral_x}",
    yaxis_title=f"Y_centrado = Promedio Actitudes - {umbral_y}",
    legend_title="Cuadrante",
    template="simple_white",
    width=None,
    height=600,
)

st.plotly_chart(fig, use_container_width=True)

# ------------------------------
# Exportaciones
# ------------------------------
st.subheader("3) Exportar")

col_a, col_b, col_c = st.columns(3)

with col_a:
    # PNG
    try:
        png_bytes = fig.to_image(format="png", scale=2)  # requiere kaleido
        st.download_button("⬇️ Descargar gráfico (PNG)", data=png_bytes, file_name="ejes_schwartz.png", mime="image/png")
    except Exception as e:
        st.info("Para exportar PNG instala `kaleido` (ya debería venir en requirements).")

with col_b:
    # PDF
    try:
        pdf_bytes = fig.to_image(format="pdf", scale=2)
        st.download_button("⬇️ Descargar gráfico (PDF)", data=pdf_bytes, file_name="ejes_schwartz.pdf", mime="application/pdf")
    except Exception:
        st.info("Para exportar PDF se usa `kaleido`. Verifica la instalación si falla.")

with col_c:
    # CSV de promedios y centrados
    out_cols = ["Colaborador", "Aptitud", "Actitud", "X_centrado", "Y_centrado", "Cuadrante"]
    csv = prom[out_cols].to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Descargar tabla de promedios (CSV)", data=csv, file_name="promedios_centrados.csv", mime="text/csv")

st.divider()
st.caption("Tip: Si agregas una columna **Departamento**, podrás filtrar en la barra lateral.")
