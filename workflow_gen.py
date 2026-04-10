from pipeline.graph import create_pipeline
app = create_pipeline()
print(app.get_graph().draw_mermaid())