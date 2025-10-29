import os
import psycopg2
import argparse
import random
import google.generativeai as genai
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

app = Flask(__name__)
CORS(app)

# Flag to control demo mode, set at runtime
DEMO_MODE = False

# 1. Initialize Clients (now reads from .env)
try:
	GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
	if not GOOGLE_API_KEY:
		raise ValueError("GOOGLE_API_KEY environment variable not set.")
	genai.configure(api_key=GOOGLE_API_KEY)
	gemini_model = genai.GenerativeModel(
		model_name='gemini-2.5-flash-lite'
		# System prompt will be added at the point of use
	)
except Exception as e:
	print(f"Error initializing Gemini: {e}")
	# Handle error appropriately, maybe exit or set a flag
	gemini_model = None 

DB_URL = os.environ.get("DATABASE_URL")

# !! IMPORTANT !!
# Make sure these column names match your database table exactly.
TABLE_NAME = "public.scores"
COL_DATA_POINT = "data_point"
COL_UNIT = "unit_of_measurement"
COL_MIN = "range_min"
COL_MAX = "range_max"
COL_ORIENTATION = "data_orientation"

# !! VERIFY THESE !!
# Please check your database and update them if they are different.
COL_TOOLTIP = "data_point_tooltip_extended"
COL_IDEAL = "benchmark_ideal"
COL_BOTTOM = "benchmark_bottom"


@app.route("/analyze", methods=["POST"])
def analyze_product():
	try:
		product = request.json.get('product')
		if not product and not DEMO_MODE:
			return jsonify({"error": "No product data provided"}), 400

		# 2. Fetch 'Social' data points from PostgreSQL
		social_data_points = []
		conn = None
		try:
			conn = psycopg2.connect(DB_URL)
			cur = conn.cursor()
			
			# Updated query to fetch all necessary context
			sql_query = f"""
				SELECT 
					{COL_DATA_POINT}, 
					{COL_UNIT}, 
					{COL_MIN}, 
					{COL_MAX}, 
					{COL_ORIENTATION},
					{COL_TOOLTIP},
					{COL_IDEAL},
					{COL_BOTTOM}
				FROM {TABLE_NAME} 
				WHERE core_category = 'Social'
			"""
			cur.execute(sql_query)
			
			rows = cur.fetchall()
			for row in rows:
				social_data_points.append({
					"data_point": row[0],
					"unit": row[1],
					"min": row[2],
					"max": row[3],
					"orientation": row[4],
					"description": row[5],
					"ideal": row[6],
					"bottom": row[7]
				})
			cur.close()
		except Exception as e:
			print(f"Database error: {e}")
			return jsonify({"error": "Database connection error"}), 500
		finally:
			if conn:
				conn.close()

		if not social_data_points:
			return jsonify({"error": "No 'Social' data points found in database."}), 500

		# 3. Handle Demo Mode Logic
		# If demo mode is on, generate random data and return immediately.
		if DEMO_MODE:
			html_items = []
			
			# --- CSS Styles for Progress Bar ---
			bar_container_style = "width: 100%; height: 10px; background-color: #e0e0e0; border-radius: 5px; display: flex; margin-top: 5px;"
			left_half_style = "width: 50%; height: 100%; border-radius: 5px 0 0 5px; display: flex; justify-content: flex-end;"
			right_half_style = "width: 50%; height: 100%; border-radius: 0 5px 5px 0; display: flex; justify-content: flex-start;"
			inner_bar_style = "height: 100%; border-radius: 5px;"
			# --- End CSS Styles ---

			for dp in social_data_points:
				data_point_name = dp['data_point']
				min_val = dp.get('min')
				max_val = dp.get('max')
				orientation = dp.get('orientation')
				
				bar_html = ""
				justification = ""
				rating = "Not Enough Information"

				try:
					# Attempt to convert range to floats
					min_f = float(min_val)
					max_f = float(max_val)

					# Apply the "max 100" rule
					max_f = min(max_f, 100.0)
					min_f = min(min_f, max_f) # Ensure min isn't > new max

					left_bar_html = ""
					right_bar_html = ""
					
					# Handle edge case where min == max (after capping)
					if min_f == max_f:
						random_score = min_f
						rating = "Average"
						justification = f"Score: <strong>{random_score:.2f}</strong>"
						# Show a full yellow bar as it's the only possible value
						bar_style = f"{inner_bar_style} width: 100%; background-color: #FFC107;"
						right_bar_html = f'<div style="{bar_style}"></div>'

					else:
						# Standard case
						random_score = random.uniform(min_f, max_f)
						mid_point = (min_f + max_f) / 2
						threshold = (max_f - min_f) * 0.15 
						
						rating = "Average"
						if orientation == 'positive': # lower is better
							if random_score < (mid_point - threshold):
								rating = "Good"
							elif random_score > (mid_point + threshold):
								rating = "Poor"
						elif orientation == 'negative': # higher is better
							if random_score > (mid_point + threshold):
								rating = "Good"
							elif random_score < (mid_point - threshold):
								rating = "Poor"
						
						justification = f"Score: <strong>{random_score:.2f}</strong>"
						
						# Calculate bar width based on deviation from midpoint
						max_deviation = (max_f - min_f) / 2
						deviation = abs(random_score - mid_point)
						bar_width_perc = (deviation / max_deviation) * 100
						
						bar_style = f"{inner_bar_style} width: {bar_width_perc}%;"

						if rating == "Good":
							right_bar_html = f'<div style="{bar_style} background-color: #4CAF50;"></div>'
						elif rating == "Poor":
							left_bar_html = f'<div style="{bar_style} background-color: #F44336;"></div>'
						elif rating == "Average":
							bar_style = f"{inner_bar_style} width: {bar_width_perc}%; background-color: #FFC107;"
							if random_score > mid_point:
								right_bar_html = f'<div style="{bar_style}"></div>'
							else:
								left_bar_html = f'<div style="{bar_style}"></div>'

					# Assemble the bar container
					bar_html = f"""
						<div style="{bar_container_style}">
							<div style="{left_half_style}">{left_bar_html}</div>
							<div style="{right_half_style}">{right_bar_html}</div>
						</div>
					"""

				except (ValueError, TypeError):
					# Handle cases where min/max are None or not numbers
					rating = "Not Enough Information"
					justification = "Invalid/missing range."
					bar_html = "" # No bar if range is invalid
				
				html_items.append(f"<li><strong>{data_point_name}: {rating}</strong>. {justification}{bar_html}</li>")
				
			analysis_html = "<ul>\n" + "\n".join(html_items) + "\n</ul>"
			return jsonify({"analysis": analysis_html})

		# 4. Prune product_info for efficiency (Only runs if not in demo mode)
		product_info = {
			"name": product.get('product_name'),
			"brand": product.get('brands'),
			"description": product.get('generic_name_en') or product.get('categories'),
			"origin": product.get('manufacturing_places') or product.get('countries_en'),
			"labels": product.get('labels')
		}

		# 5. Construct the data points list for the prompt
		data_points_list_items = []
		for dp in social_data_points:
			data_points_list_items.append(
				f"""- Data Point: {dp['data_point']}
  Description: {dp['description']}
  Range: {dp['min']} to {dp['max']} (Unit: {dp['unit']})
  Bottom Benchmark: {dp['bottom']}
  Ideal Benchmark: {dp['ideal']}
  Orientation: {dp['orientation']} (positive=lower is better, negative=higher is better)
"""
			)
		data_points_list = "\n".join(data_points_list_items)

		# 6. Create the new System Prompt
		system_prompt = """You are a precise, data-driven social impact analyst for Semo.
Your analysis is for 'Semo', a project focused on promoting positive ecological and social impacts.
Your task is to analyze a food product and **estimate a specific numeric score** for each "Social" data point.

You will be given product data (brand, name, origin, labels). Use this as your starting point, but **you must also use your broad general knowledge** about the brand (e.g., its corporate reputation), the product category (e.g., coffee), and the origin country to infer a score.

--- SCORING LOGIC ---
For each data point, you will receive:
1.  **Description:** The detailed goal of the metric. Read this carefully.
2.  **Range & Unit:** The valid scale for your score (e.g., "0.00 to 1.00 (Percentage)" or "-100 to 100 (Index)").
3.  **Ideal/Bottom Benchmarks:** These guide what is "good" vs "bad" on that scale.

Your primary goal is to **estimate a specific numeric score (e.g., 0.65, or 35, or -20) for every single data point.**
- Your score *must* be within the given 'Range'.
- Use your knowledge to justify where the product stands between the 'Bottom Benchmark' and the 'Ideal Benchmark'.
- **Do not avoid scoring.** You must provide a quantitative estimate for every item based on your reasoning, even if it's a "neutral" or "poor" score.

--- OUTPUT FORMAT ---
Format the output as clean HTML.
- Use <ul> for the entire list.
- Use <li> for each data point.
- Inside the <li>, use <strong> for the data point name and your **estimated score** (including its unit if relevant).
- Example: "<strong>Access to tools, technology, or facilities: 0.45</strong>"
- Example: "<strong>Public availability of entry requirements: -10</strong>"
- Follow with a *very brief* justification (1 sentence max) explaining *how you inferred* that specific score.
"""

		user_prompt = f"""
Analyze the following product:
--- PRODUCT DATA ---
{product_info}
--- END PRODUCT DATA ---

Assess the product against these social data points. Provide a numeric score for each one.
--- SOCIAL DATA POINTS ---
{data_points_list}
--- END SOCIAL DATA POINTS ---
"""
		
		# 7. Call Gemini API
		if not gemini_model:
			return jsonify({"error": "Gemini client not initialized."}), 500

		# Re-create the model instance with the dynamic system prompt
		model_with_system_prompt = genai.GenerativeModel(
			model_name='gemini-2.5-flash-lite',
			system_instruction=system_prompt
		)
		
		generation_config = genai.types.GenerationConfig(
			max_output_tokens=4096,
			response_mime_type="text/plain" # Ensure HTML is treated as plain text
		)

		response = model_with_system_prompt.generate_content(
			user_prompt,
			generation_config=generation_config
		)

		analysis_html = response.text
		return jsonify({"analysis": analysis_html})

	except Exception as e:
		print(f"Server error: {e}")
		return jsonify({"error": "An internal server error occurred."}), 500

if __name__ == "__main__":
	# Setup command-line argument parsing
	parser = argparse.ArgumentParser(description="Run the analysis server.")
	parser.add_argument(
		'--demo-llm', 
		action='store_true', 
		help='Run in demo mode, skipping LLM calls and generating random scores.'
	)
	args = parser.parse_args()
	
	# Set the global demo mode flag based on the argument
	DEMO_MODE = args.demo_llm
	
	if DEMO_MODE:
		print("******************************")
		print("** RUNNING IN DEMO-LLM MODE **")
		print("** Gemini API WILL NOT BE CALLED **")
		print("******************************")
	else:
		if not gemini_model:
			print("******************************")
			print("** ERROR: GEMINI API FAILED TO INITIALIZE **")
			print("** Check GOOGLE_API_KEY **")
			print("******************************")
			# Optionally exit if the model is required
			# exit(1) 

	app.run(port=5000, debug=True)