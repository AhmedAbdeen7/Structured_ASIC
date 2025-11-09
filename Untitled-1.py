# %%
from datasets import load_dataset
dataset = load_dataset("squad")

# %%
from transformers import AutoTokenizer, AutoModelForQuestionAnswering, pipeline
tokenizer = AutoTokenizer.from_pretrained("distilbert-base-uncased-distilled-squad")
model = AutoModelForQuestionAnswering.from_pretrained("distilbert-base-uncased-distilled-squad")
qa_pipeline = pipeline("question-answering", model=model, tokenizer=tokenizer)


# %%
context = dataset['validation'][0]['context']
question = dataset['validation'][0]['question']

result = qa_pipeline({'context': context, 'question': question})
print("Q:", question)
print("A:", result['answer'])

# %%
from evaluate import load

metric = load("squad")
predictions = []
references = []

for example in dataset['validation'].select(range(100)):
    pred = qa_pipeline({'context': example['context'], 'question': example['question']})['answer']
    predictions.append({'id': example['id'], 'prediction_text': pred})
    references.append({'id': example['id'], 'answers': example['answers']})

result = metric.compute(predictions=predictions, references=references)
print("Exact Match:", result['exact_match'])
print("F1 Score:", result['f1'])



