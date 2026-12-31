"""Exercise the depth-clipped live brush and its committed surface."""
import numpy as np
import manifold3d as md
from PySide6.QtGui import QImage, QPainter
from main import QApplication, Window, STYLE, Model


def check():
    app = QApplication([])
    app.setStyleSheet(STYLE)
    w = Window()
    w.resize(1366, 768)
    w.show()
    app.processEvents()
    v = w.v
    for hollow in (True, False):
        solid = (md.Manifold.cylinder(4, 5, 5, 96, True)
                 - md.Manifold.cylinder(8, 2, 2, 96, True)
                 if hollow else md.Manifold.sphere(5, 96))
        mesh = solid.to_mesh()
        w.load(Model(mesh.vert_properties.copy(), mesh.tri_verts.copy()), "Teste")
        w.choose(0)
        w.diameter.setValue(1.4)
        v.camera(0, np.pi / 2)
        v.plane = v.basis()
        stroke = np.array([[-6., -1.], [6., 1.]])
        v.nodes = [[q, np.zeros(2), -1] for q in stroke]
        image = QImage(v.size(), QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        try:
            v.paint_on_surface(painter, v.screen(stroke))
        finally:
            painter.end()
        alpha = lambda x, y: image.pixelColor(*np.rint(v.screen(np.array([x, y]))).astype(int)).alpha()
        assert alpha(-6, -1) == 0 and alpha(3, .5) == 255
        assert alpha(0, 0) == (0 if hollow else 255)
        v.finish()
        assert not w.layer.origin, w.tip.text()
        ids = w.layer.marks[0].ids
        centers = w.m.p[w.m.f[ids]].mean(1)
        assert len(ids) and centers[:, 2].min() >= 0
        if hollow:
            assert np.linalg.norm(centers[:, :2], axis=1).min() > 1.99
        v.camera(.8, .4)
        assert v.coverage_image is None
        w.back()
        assert len(w.m.f) == len(mesh.tri_verts)
    w.dirty = False
    w.close()


if __name__ == "__main__":
    check()
