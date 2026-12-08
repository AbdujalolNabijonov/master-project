# train_model.py
# Trains the Decision Tree from the CSV file. This is the only AI model that makes the prediction.
# app.py calls train() when the server starts (takes less than a second).
# You can also run it alone:  python train_model.py
import csv
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.model_selection import train_test_split
from sklearn.metrics import confusion_matrix, f1_score

FEATURES = ["soil_moisture", "temperature", "light", "humidity"]


def train():
    # read the CSV
    X, y = [], []
    with open("data/irrigation_dataset.csv") as f:
        for row in csv.DictReader(f):
            X.append([float(row[name]) for name in FEATURES])
            y.append(row["label"])

    # 80% train, 20% test (same share of each class in both)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42)

    tree = DecisionTreeClassifier(max_depth=4, random_state=42)
    tree.fit(X_train, y_train)

    # check on the 100 rows the tree has never seen
    predicted = tree.predict(X_test)
    classes = list(tree.classes_)
    accuracy = sum(p == t for p, t in zip(predicted, y_test)) / len(y_test)
    metrics = {
        "train_rows": len(X_train),
        "test_rows": len(X_test),
        "accuracy": round(accuracy, 2),
        "macro_f1": round(f1_score(y_test, predicted, average="macro"), 2),
        "classes": [str(c) for c in classes],
        "confusion_matrix": confusion_matrix(y_test, predicted, labels=classes).tolist(),
        "importance": dict(zip(FEATURES, tree.feature_importances_.round(2).tolist())),
        "rules": export_text(tree, feature_names=FEATURES),
    }
    return tree, metrics


if __name__ == "__main__":
    tree, metrics = train()
    print("accuracy:", metrics["accuracy"], " macro F1:", metrics["macro_f1"])
    print("confusion matrix (rows = true):", metrics["classes"])
    for row in metrics["confusion_matrix"]:
        print("  ", row)
    print("feature importance:", metrics["importance"])
    print(metrics["rules"])
