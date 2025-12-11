# explanations.py
"""
Human-readable explanations for common lab tests.
Function:
  - get_explanation(test_name)
Add to this dictionary for more tests.
"""

EXPLANATIONS = {
    "hemoglobin": "Hemoglobin carries oxygen in the blood. Low levels suggest anemia; high levels may reflect dehydration or other causes.",
    "rbc": "Red blood cell count measures the number of red blood cells. Low RBC indicates anemia.",
    "wbc": "White blood cell count; high values suggest infection or inflammation, low values may indicate bone marrow problems.",
    "platelet": "Platelets are involved in clotting. Low platelets increase bleeding risk; high platelets could indicate inflammation.",
    "alt": "Alanine aminotransferase (ALT) is a liver enzyme. Elevated ALT can indicate liver injury.",
    "ast": "Aspartate aminotransferase (AST) is a liver enzyme; rises in liver or muscle injury.",
    "bilirubin": "Bilirubin is produced by the breakdown of red blood cells. High levels can cause jaundice.",
    "creatinine": "Creatinine is a marker of kidney function; rising creatinine suggests reduced kidney filtration.",
    "urea": "Urea (BUN) is a kidney function marker and is affected by hydration and protein intake.",
    "sodium": "Sodium is a major electrolyte; low or high values affect fluid balance and neurological function.",
    "potassium": "Potassium is critical for heart and muscle function; abnormal levels are potentially dangerous.",
    "tsh": "Thyroid Stimulating Hormone regulates thyroid function. Abnormal TSH suggests thyroid dysfunction.",
    "vitamind": "Vitamin D is important for bone health and immunity; deficiency is common.",
    "vitaminb12": "Vitamin B12 is necessary for red blood cell production and nerve function; deficiency causes macrocytic anemia.",
    "iron": "Serum iron provides short-term measure of iron status; low iron suggests iron deficiency.",
    "tibc": "Total iron-binding capacity reflects the blood's capacity to bind iron; increases in iron deficiency.",
    "transferrin": "Transferrin transports iron; transferrin saturation helps assess iron stores.",
    # Add more as needed...
}

def get_explanation(name: str) -> str:
    if not name:
        return ""
    key = name.lower()
    # normalize simple variations
    key = key.replace(" ", "").replace("-", "")
    return EXPLANATIONS.get(key, "")

