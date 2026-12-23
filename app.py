from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_mail import Mail, Message
from dotenv import load_dotenv
import os
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from PIL import Image
import torch
from transformers import ViTImageProcessor, ViTForImageClassification

load_dotenv()

# Create Flask app instance first
app = Flask(__name__)

# Configure Flask app
app.secret_key = os.getenv('SECRET_KEY') or os.urandom(24)
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload

# Configure Flask-Mail
app.config['MAIL_SERVER'] = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.getenv('MAIL_USE_TLS', 'true').lower() == 'true'
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')
mail = Mail(app)

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Load pretrained Vision Transformer model and processor
image_processor = ViTImageProcessor.from_pretrained('google/vit-base-patch16-224')
model = ViTForImageClassification.from_pretrained('google/vit-base-patch16-224')

# Mock Database to store classifications
class MockDatabase:
    def __init__(self):
        self.classifications = []

    def add_classification(self, image_path, category, confidence):
        classification_id = str(uuid.uuid4())
        classification = {
            'id': classification_id,
            'image_path': image_path,
            'category': category,
            'confidence': confidence,
            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.classifications.append(classification)
        return classification

    def get_all_classifications(self):
        return self.classifications

    def get_classification_by_id(self, id):
        for classification in self.classifications:
            if classification['id'] == id:
                return classification
        return None

db = MockDatabase()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def map_imagenet_to_waste(label: str) -> str:
    organic = [
        "banana", "apple", "orange", "food", "carrot", "broccoli", "vegetable", "fruit",
        "rotten apple","rotten","apple core","decayed","organic","plant", "potato",
        "onion", "cabbage", "lettuce", "eggplant", "zucchini"
    ]
    recyclable = [
        "bottle", "can", "plastic", "carton", "glass", "paper", "magazine", "newspaper",
        "tin", "box", "envelope", "aluminum", "drink", "container", "carton", "book", "folder",
        "notebook", "document", "letter", "sheet", "receipt", "newspap", "pap", "page"
    ]
    label = label.lower()
    for keyword in organic:
        if keyword in label:
            return "Organic Waste"
    for keyword in recyclable:
        if keyword in label:
            return "Recyclable Waste"
    return "General Waste"

def classify_image(image_path):
    image = Image.open(image_path)
    inputs = image_processor(images=image, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**inputs)
    logits = outputs.logits
    probabilities = torch.softmax(logits, dim=1).squeeze()
    confidence, predicted_class = torch.max(probabilities, dim=0)
    imagenet_label = model.config.id2label[predicted_class.item()]
    print('Predicted ImageNet label:', imagenet_label)  # Debug line to help refine mappings
    category = map_imagenet_to_waste(imagenet_label)
    return category, confidence.item()

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/upload', methods=['GET', 'POST'])
def upload_page():
    if request.method == 'POST':
        file = request.files.get('file')
        if not file or file.filename == '':
            flash('No file selected!')
            return redirect(request.url)
        if allowed_file(file.filename):
            filename = secure_filename(file.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(save_path)
            category, confidence = classify_image(save_path)
            classification = db.add_classification(save_path, category, confidence)
            session['last_classification_id'] = classification['id']
            return redirect(url_for('show_result', classification_id=classification['id']))
        else:
            flash('Allowed file types are png, jpg, jpeg, gif')
            return redirect(request.url)
    return render_template('upload.html')

@app.route('/result/<classification_id>')
def show_result(classification_id):
    classification = db.get_classification_by_id(classification_id)
    if classification:
        return render_template('result.html', classification=classification)
    else:
        flash('Classification not found')
        return redirect(url_for('upload_page'))

@app.route('/dashboard')
def dashboard():
    classifications = db.get_all_classifications()
    return render_template('dashboard.html', classifications=classifications)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/resources')
def resources():
    return render_template('resources.html')

@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        subject = request.form.get('subject', '')
        message = request.form['message']
        contact_reason = request.form.get('contactReason', '')
        msg_body = f"Name: {name}\nEmail: {email}\nReason: {contact_reason}\nSubject: {subject}\nMessage:\n{message}"

        msg = Message(subject=f"Contact Form Submission: {subject or 'No Subject'}",
                      sender=app.config['MAIL_USERNAME'],
                      recipients=[os.getenv('MAIL_RECIPIENT') or app.config['MAIL_USERNAME']],
                      body=msg_body)
        mail.send(msg)
        flash('Thank you for your feedback! Your message has been sent.')
        return redirect(url_for('contact'))
    return render_template('contact.html')

@app.route('/chatbot')
def chatbot():
    return render_template('chatbot.html')

if __name__ == "__main__":
    app.run(debug=True)
