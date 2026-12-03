"""
Real-time Speech-to-Text WebSocket endpoint.

Accepts audio chunks from frontend and streams transcription results back.
Uses Deepgram WebSocket for ultra-low latency (~300ms).
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.websockets import WebSocketState

# from app.core.dependencies import get_current_user_ws  # TODO: Add WS auth
# from app.schemas.auth import UserProfile

try:
    from deepgram import AsyncDeepgramClient
    from deepgram.core.events import EventType
    DEEPGRAM_AVAILABLE = True
except ImportError:
    DEEPGRAM_AVAILABLE = False

from app.core.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/realtime", tags=["realtime-stt"])


@router.websocket("/stt")
async def realtime_stt_websocket(
    websocket: WebSocket,
    language: str = "en",
    # user: UserProfile = Depends(get_current_user_ws),  # TODO: Add WS auth
):
    """
    Real-time Speech-to-Text WebSocket endpoint.
    
    Protocol:
    1. Client connects to ws://localhost:8000/api/v1/realtime/stt?language=bn
    2. Client sends audio chunks as binary data
    3. Server streams back JSON messages:
       - {"type": "transcript", "text": "...", "is_final": false}
       - {"type": "error", "message": "..."}
    4. Client sends {"type": "stop"} to end session
    
    Query parameters:
    - language: Language code (e.g., "en", "bn", "hi", "es") - default "en"
    """
    await websocket.accept()
    logger.info(f"🔌 Real-time STT WebSocket connected (language={language})")
    
    if not DEEPGRAM_AVAILABLE:
        await websocket.send_json({
            "type": "error",
            "message": "Deepgram not available. Install deepgram-sdk."
        })
        await websocket.close()
        return
    
    settings = get_settings()
    if not settings.deepgram_api_key:
        await websocket.send_json({
            "type": "error",
            "message": "Deepgram not configured. Set DEEPGRAM_API_KEY."
        })
        await websocket.close()
        return
    
    # Create Deepgram client
    deepgram_client = AsyncDeepgramClient(api_key=settings.deepgram_api_key)
    
    try:
        # Connect to Deepgram
        async with deepgram_client.listen.v1.connect(
            model="nova-3",
            language=language,
            smart_format=True,
            interim_results=True,
            endpointing=300,  # ms of silence before considering speech ended
        ) as dg_connection:
            
            logger.info(f"✅ Deepgram WebSocket connected (language={language})")
            
            # Deepgram event handlers
            async def on_open(open_event):
                logger.info("✅ Deepgram connection opened")
                await websocket.send_json({"type": "ready"})
            
            async def on_message(result):
                try:
                    # Extract transcript
                    if hasattr(result, 'channel') and result.channel and hasattr(result.channel, 'alternatives'):
                        alternatives = result.channel.alternatives
                        if alternatives and len(alternatives) > 0:
                            transcript = alternatives[0].transcript
                            if transcript:
                                is_final = getattr(result, 'is_final', False)
                                speech_final = getattr(result, 'speech_final', False)
                                
                                # Send to frontend
                                await websocket.send_json({
                                    "type": "transcript",
                                    "text": transcript,
                                    "is_final": is_final,
                                    "speech_final": speech_final,
                                })
                                
                                logger.info(f"📨 Transcript: '{transcript}' (final={is_final})")
                except Exception as e:
                    logger.error(f"Error processing Deepgram message: {e}")
            
            async def on_error(error):
                logger.error(f"❌ Deepgram error: {error}")
                await websocket.send_json({
                    "type": "error",
                    "message": str(error)
                })
            
            async def on_close(close_event):
                logger.info("🔒 Deepgram connection closed")
            
            # Register Deepgram handlers
            dg_connection.on(EventType.OPEN, on_open)
            dg_connection.on(EventType.MESSAGE, on_message)
            dg_connection.on(EventType.ERROR, on_error)
            dg_connection.on(EventType.CLOSE, on_close)
            
            # Start Deepgram listener in background
            listener_task = asyncio.create_task(dg_connection.start_listening())
            
            # Wait a bit for connection
            await asyncio.sleep(0.2)
            
            # Forward audio from client to Deepgram
            try:
                async for message in websocket.iter_bytes():
                    # Binary message = audio chunk
                    await dg_connection.send_media(message)
                    logger.debug(f"📤 Forwarded {len(message)} bytes to Deepgram")
                    
            except WebSocketDisconnect:
                logger.info("Client disconnected")
            except Exception as e:
                logger.error(f"Error in audio forwarding: {e}")
            finally:
                # Cleanup
                listener_task.cancel()
                try:
                    await listener_task
                except asyncio.CancelledError:
                    pass
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}", exc_info=True)
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.send_json({
                "type": "error",
                "message": f"Server error: {e}"
            })
    finally:
        if websocket.client_state == WebSocketState.CONNECTED:
            await websocket.close()
        logger.info("🔌 WebSocket closed")
