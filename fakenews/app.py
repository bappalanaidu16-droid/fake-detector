from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from transformers import pipeline
import requests
from bs4 import BeautifulSoup
import traceback

app = Flask(__name__)
CORS(app)

# Initialize the pipeline globally so it's loaded on startup
# This might take a moment when running for the first time
print("Loading model... This may take a minute...")
# Using a lightweight Fake News detection model
model_name = "mrm8488/bert-tiny-finetuned-fake-news-detection"
try:
    classifier = pipeline("text-classification", model=model_name)
    print("Model loaded successfully.")
except Exception as e:
    print(f"Error loading model: {e}")
    classifier = None

def extract_text_from_url(url):
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser')
        # Extract text from paragraphs
        paragraphs = soup.find_all('p')
        text = ' '.join([p.get_text() for p in paragraphs])
        
        # Fallback if no paragraphs are found
        if not text.strip():
            text = soup.get_text(separator=' ', strip=True)
            
        return text[:2000] # Limit length to avoid overwhelming the model
    except Exception as e:
        print(f"Error extracting URL: {e}")
        return None

def analyze_content(text):
    if not classifier:
        return {"error": "Model not loaded properly."}
        
    try:
        # The model usually has a max length limit (e.g., 512 tokens)
        # We'll truncate the input slightly to be safe
        truncated_text = text[:1500] 
        
        # Run inference
        result = classifier(truncated_text)[0]
        
        label = result['label'].upper()
        score = result['score']
        
        # Map labels based on typical model outputs
        # Often LABEL_0 is true/reliable, LABEL_1 is fake/unreliable
        # or they explicitly say "REAL" / "FAKE"
        is_fake = False
        if "FAKE" in label or label == "LABEL_1" or label == "UNRELIABLE":
            is_fake = True
            
        final_result = "Fake" if is_fake else "Real"
        
        # If confidence score is close to 0.5 (e.g., between 0.45 and 0.55), 
        # or whatever the pipeline returns, we flag it as uncertain.
        # Since it's binary classification, the score is usually for the winning class (i.e. > 0.5)
        # We can map scores < 0.60 to Uncertain for demonstration purposes.
        confidence_percent = round(score * 100, 1)
        
        if score < 0.65:
            final_result = "Uncertain"
            explanation = "The AI is not highly confident in its assessment."
        elif is_fake:
            explanation = "This content shares characteristics commonly found in misinformation or fake news."
        else:
            explanation = "This content appears consistent with reliable information sources."
            
        return {
            "result": final_result,
            "confidence": confidence_percent,
            "explanation": explanation,
            "raw_label": label
        }
    except Exception as e:
        print(f"Prediction error: {e}")
        print(traceback.format_exc())
        return {"error": f"Failed to analyze content: {str(e)}"}

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/analyze', methods=['POST'])
def analyze_article():
    data = request.json
    if not data or 'content' not in data:
        return jsonify({"error": "No content provided."}), 400
        
    user_input = data['content'].strip()
    
    if not user_input:
        return jsonify({"error": "Empty input."}), 400
        
    # Check if input is URL
    if user_input.startswith(('http://', 'https://')):
        print(f"Scraping URL: {user_input}")
        text_to_analyze = extract_text_from_url(user_input)
        if not text_to_analyze:
            return jsonify({"error": "Failed to extract text from the provided URL."}), 400
    else:
        text_to_analyze = user_input
        
    analysis_result = analyze_content(text_to_analyze)
    
    if "error" in analysis_result:
        return jsonify({"error": analysis_result["error"]}), 500
        
    return jsonify(analysis_result)

if __name__ == '__main__':
    # Run the app locally
    app.run(debug=True, host='0.0.0.0', port=5000)
