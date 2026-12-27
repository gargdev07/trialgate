"""Small dependency-free stress test for grayscale classification callbacks."""
import csv
import io

from .core import ident, require


def half_resolution(image):
    """Average each 2x2 block of byte pixels and restore shape by nearest neighbor."""
    require(image and image[0], "Empty grayscale image")
    width = len(image[0])
    require(len(image) % 2 == width % 2 == 0, "Even dimensions required")
    require(all(len(row) == width and all(type(p) is int and 0 <= p <= 255 for p in row)
                for row in image), "Expected rectangular rows of byte pixels")
    result = []
    for y in range(0, len(image), 2):
        row = []
        for x in range(0, width, 2):
            value = sum(image[j][i] for j in (y, y + 1) for i in (x, x + 1)) // 4
            row.extend((value, value))
        result.extend((row, row.copy()))
    return result


def paired_predictions(images, predict, transform=half_resolution):
    """Run a deterministic classifier on each image and its transformed copy."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["sample", "clean", "degraded"])
    for sample, image in images.items():
        require(ident(sample), "Invalid sample ID")
        changed = transform([list(row) for row in image])
        before = predict([list(row) for row in image])
        after = predict(changed)
        require(ident(before) and ident(after), "Classifier must return label strings")
        writer.writerow([sample, before, after])
    return stream.getvalue()
