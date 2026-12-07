
from app.services.diff_parser import get_added_lines


# Test 1 : Nouveau fichier
def test_new_file():

    patch = """@@ -0,0 +1,3 @@
+import os
+password = "test"
+print(password)"""

    assert get_added_lines(patch) == [1, 2, 3]


# Test 2 : Modification d'une ligne
def test_modified_line():

    patch = """@@ -5,3 +5,3 @@
 def calculate():
-    return 10
+    return 20
 print(calculate())"""

    assert get_added_lines(patch) == [6]


# Test 3 : Suppression d'une ligne
def test_deleted_line():

    patch = """@@ -1,3 +1,2 @@
 import os
-password = "test"
 print("Hello")"""

    assert get_added_lines(patch) == []


# Test 4 : Plusieurs blocs de modifications
def test_multiple_hunks():

    patch = """@@ -1,2 +1,3 @@
 import os
+import hashlib
 print("Hello")
@@ -10,2 +11,3 @@
 def test():
+    print("New line")
     pass"""

    assert get_added_lines(patch) == [2, 12]


# Test 5 : Diff vide
def test_empty_patch():

    assert get_added_lines("") == []


# Test 6 : Ajout d'une seule ligne
def test_single_line():

    patch = """@@ -0,0 +1 @@
+print("Hello")"""

    assert get_added_lines(patch) == [1]


# Test 7 : Ligne vide ajoutee
def test_added_blank_line():

    patch = """@@ -1,2 +1,3 @@
 import os
+
 print("Hello")"""

    assert get_added_lines(patch) == [2]
