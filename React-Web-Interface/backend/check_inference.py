"""Exercise checkpoint loading and HTTP inference without clinical data."""
import io
import os
import tempfile
from pathlib import Path
import torch
from PIL import Image

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "fixture.pth"
    os.environ["CANCERAI_MODEL_PATH"] = str(path)
    import app

    client = app.app.test_client()
    assert not app.MODEL_LOADED
    assert client.post("/predict").status_code == 503
    torch.manual_seed(42)
    config = dict(num_conv_blocks=4, filters_multiplier=1, kernel_sizes=[3]*4,
                  use_batch_norm=True, conv_dropout=.1, dense_units=[16],
                  dense_dropout=.1, learning_rate=.001)
    names = ["colon_aca", "colon_n", "lung_aca", "lung_n", "lung_scc"]
    model = app.CancerNASModel(config, len(names)).eval()
    torch.save(dict(config=config, class_names=names,
                    model_state_dict=model.state_dict()), path)
    app.model, app.class_names = app.load_model()
    app.MODEL_LOADED = True
    assert client.post("/predict").status_code == 400
    image = Image.new("RGB", (128, 128), (90, 50, 80))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    buf.seek(0)
    response = client.post("/predict", data={"image": (buf, "fixture.png")})
    assert response.status_code == 200, response.get_json()
    result = response.get_json()
    scores = {p["original_class"]: p["probability"] for p in result["predictions"]}
    with torch.no_grad():
        expected = model(app.transform(image).unsqueeze(0))[0].softmax(0)
    torch.testing.assert_close(torch.tensor([scores[n] for n in names]), expected)
    assert result["model_accuracy"] is None
    print("Synthetic checkpoint and five-class HTTP inference passed")
