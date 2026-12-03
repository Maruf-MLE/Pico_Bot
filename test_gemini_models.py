import google.genai as genai
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Test models in order of preference
test_models = [
    'gemini-flash-latest',
    'gemini-2.5-flash',
    'gemini-3.5-flash-lite',
    'gemini-3.6-flash',
    'gemini-3.7-flash',
    'gemini-flash-lite-latest',
    'gemini-pro-latest',
]

print('Testing Gemini models...\n')

api_key = os.getenv('GEMINI_API_KEY')
if not api_key:
    print('❌ Error: GEMINI_API_KEY not found in .env file')
    exit(1)

client = genai.Client(api_key=api_key)

working_model = None

for model_name in test_models:
    try:
        print(f'Testing {model_name}...')
        response = client.models.generate_content(
            model=model_name,
            contents='Say Hello in one word.'
        )
        print(f'✅ {model_name} works! Response: {response.text.strip()}')
        working_model = model_name
        print(f'\n🎯 WORKING MODEL: {model_name}\n')
        break
    except Exception as e:
        error_msg = str(e)
        if '503' in error_msg or 'high demand' in error_msg.lower():
            print(f'⚠️ {model_name} - High demand (503)\n')
        elif '404' in error_msg or 'not found' in error_msg.lower():
            print(f'❌ {model_name} - Not found (404)\n')
        else:
            print(f'❌ {model_name} - Error: {error_msg[:100]}\n')

if working_model:
    print(f'\n✅ Update .env with: GEMINI_MODEL={working_model}')
else:
    print('\n❌ No working model found. Try again later.')
