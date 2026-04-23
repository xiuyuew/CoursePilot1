import uuid
import gradio as gr

from agent.orchestrator import run_coursepilot
from agent.memory import clear_memory


def create_session_id():
    return f"session_{uuid.uuid4().hex[:8]}"


def chat_with_coursepilot(user_message, chat_history, session_id):
    chat_history = chat_history or []

    if not user_message or not user_message.strip():
        return chat_history, "", session_id

    try:
        result = run_coursepilot(user_message, session_id=session_id)
        final_response = result["final_response"]

        chat_history = chat_history + [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": final_response},
        ]

        return chat_history, "", session_id

    except Exception as e:
        print("Gradio chat error:", repr(e))
        chat_history = chat_history + [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": f"[Error] {e}"},
        ]
        return chat_history, "", session_id


def reset_session(session_id):
    try:
        clear_memory(session_id)
    except Exception as e:
        print("Reset memory error:", repr(e))

    new_session_id = create_session_id()
    return [], "", new_session_id


with gr.Blocks(title="CoursePilot") as demo:
    gr.Markdown("# CoursePilot")
    gr.Markdown("An Agentic Coursework Assistant for Students")

    session_id_state = gr.State(create_session_id())

    chatbot = gr.Chatbot(
        label="CoursePilot Chat",
        height=420
    )

    with gr.Row():
        user_input = gr.Textbox(
            label="Your question",
            placeholder="Example: Check the latest feedback for COM6104 and recommend two related resources.",
            scale=8
        )
        send_button = gr.Button("Send", scale=1)

    reset_button = gr.Button("Reset Session")

    send_button.click(
        fn=chat_with_coursepilot,
        inputs=[user_input, chatbot, session_id_state],
        outputs=[chatbot, user_input, session_id_state]
    )

    user_input.submit(
        fn=chat_with_coursepilot,
        inputs=[user_input, chatbot, session_id_state],
        outputs=[chatbot, user_input, session_id_state]
    )

    reset_button.click(
        fn=reset_session,
        inputs=[session_id_state],
        outputs=[chatbot, user_input, session_id_state]
    )

if __name__ == "__main__":
    demo.launch(inbrowser=True)