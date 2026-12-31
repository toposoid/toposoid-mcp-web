'''
  Copyright (C) 2025  Linked Ideal LLC.[https://linked-ideal.com/]
 
  This program is free software: you can redistribute it and/or modify
  it under the terms of the GNU Affero General Public License as
  published by the Free Software Foundation, version 3.
 
  This program is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  GNU Affero General Public License for more details.
 
  You should have received a copy of the GNU Affero General Public License
  along with this program.  If not, see <http://www.gnu.org/licenses/>.
'''

import os
import base64
import anyio
import httpx
import pytest
#from mcp.client import Client
from server import combine_knowledge_trees, create_knowledge_leaf, get_upload_error_message, mcp, upload 
from model import AnalyzedEdgeMCP, DeductionStatusMCP, DocumentUploadResponseMCP, DocumentRegisterProgressResponseMCP, SearchResponseMCP, SentenceInfoRequestMCP, SentenceForDeductionRequestMCP, SentenceForDeductionResponseMCP, FeatureInfoRequestMCP, FeatureForDeductionRequestMCP, DeductionResultMCP, SentenceRelationsRequestMCP, KnowledgeBaseSideInfoMCP, UploadStatusMCP
import time
import copy
from fastmcp.utilities.tests import asgi_client
from pydantic import TypeAdapter
import itertools
from ToposoidCommon.model import Document, KeyValueStoreInfo, RegisteredDocumentContentResult, TransversalState, UploadContentContext, UploadResult
from ToposoidCommon.constants import FeatureType
import ToposoidCommon as tc
from fastapi.encoders import jsonable_encoder
import shutil
from pathlib import Path
import pytest_asyncio
IN_MEMORY_DB_UTILS =  tc.InMemoryDbUtils()
RSA_UTILS = tc.RsaUtils()
SHARED_IMAGE_DIR = "/tmp/inbox/images/"
SHARED_TABLE_DIR = "/tmp/inbox/tables/"
READ_TIMEOUT = 60.0
timeout = httpx.Timeout(5.0, read=READ_TIMEOUT)
import time


apiToken = "hauApeYNdWgUg4Td0mT38d/TKx1hWX2QdbRc2kXPRi7iYIW9X+SmhnmivFuiPsLNOzaeIDPCpopZaMQE8JCkAA=="
transversalStateOnInitialState = TransversalState(userId="ossuser", username="guest", roleId=0, csrfToken = RSA_UTILS.encrypt("ossuser"+apiToken))
transversalState = TransversalState(userId="ossuser", username="guest", roleId=0, csrfToken = apiToken)
transversalStateStr = str(jsonable_encoder(transversalState)).replace("'", "\"")

CUSTOM_HEADER = {
    "X_TOPOSOID_TRANSVERSAL_STATE": transversalStateStr
}

@pytest.fixture(scope="session")
def mcp_server():
    yield mcp



@pytest_asyncio.fixture(scope="session", autouse=True)
async def test_environment():
    # コンストラクタ相当
    print("テスト全体の初期化")
    # API接続、テストデータ登録など
    IN_MEMORY_DB_UTILS.getData(KeyValueStoreInfo(identifier=transversalState.userId, key="TOPOSOID_API_TOKEN", value=""), transversalStateOnInitialState)
    # ナレッジ登録
    documentUploadResponseMCP:DocumentUploadResponseMCP = await register_knowledge("test_data/JAPANESE_DOCUMENT_FOR_TEST.pdf")
    time.sleep(60)
    
    yield

    # デストラクタ相当
    print("テスト全体の終了処理")
    # 接続切断、登録データ削除など
    IN_MEMORY_DB_UTILS.removeData(KeyValueStoreInfo(identifier=transversalState.userId, key="TOPOSOID_API_TOKEN", value=""), transversalState)


async def register_knowledge(file_name):
    try:
        with open(file_name, "rb") as f:
            file_bytes: bytes = f.read()            
    except Exception as e:
        return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=6, message=str(e)))
    
    uploadResult:UploadResult = await upload(Path(file_name).name, file_bytes, FeatureType.DOCUMENT.value, transversalStateStr)

    message = get_upload_error_message(uploadResult)
    if not message == "":
        return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=uploadResult.status, message=message))

    document = Document(documentId="", filename=Path(file_name).name, url=uploadResult.url, size=0)
    register_response = await anyio.to_thread.run_sync(_call_sync_registerDocument, document, transversalStateStr)
    registeredDocumentContentResult = RegisteredDocumentContentResult.model_validate(register_response.json())
    if not registeredDocumentContentResult.statusInfo.status == "OK": 
        return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=-1, message="The upload process failed."))
        
    documentUploadResponseMCP = DocumentUploadResponseMCP(documentId=registeredDocumentContentResult.document.documentId, uploadStatusMCP=UploadStatusMCP(status="success", statusCode=1, message=""))
    return documentUploadResponseMCP


def _call_sync_registerDocument(document:Document, transversalState:str) -> dict:
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    host = f"{os.environ['TOPOSOID_CONTENTS_ADMIN_WEB_HOST']}:{os.environ['TOPOSOID_CONTENTS_ADMIN_WEB_PORT']}"
    with httpx.Client(timeout=timeout) as client:
        register_response = client.post(
            f"http://{host}/registerDocument",
            json=document.model_dump(),  # Pydanticモデルはdict化して渡す
            headers=headers
        )            
        return register_response


"""
@pytest.mark.asyncio
async def test_upload_document_tool_integration(mcp_server):
    real_file_path = "test_data/JAPANESE_DOCUMENT_FOR_TEST.pdf"
    
    assert os.path.exists(real_file_path), f"テストファイルがありません: {real_file_path}"
    
    test_file_name = os.path.basename(real_file_path)
    with open(real_file_path, "rb") as f:
        real_file_bytes = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    test_file_base64 = base64.b64encode(real_file_bytes).decode("utf-8")

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "upload_document", 
            arguments={
                "file_name": test_file_name,
                "file_base64": test_file_base64  # 文字列データを安全に引き渡す
            }
        )

    assert len(result.content) == 1
    registDocumentContentResult = DocumentUploadResponseMCP.model_validate_json(result.content[0].text )

    assert registDocumentContentResult.uploadStatusMCP.status == "success"
    document_id = registDocumentContentResult.documentId

    count = 0
    while True:
        async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
            result = await client.call_tool(
                "get_document_registration_progress", 
                arguments={
                    "document_id": document_id,
                }
            )

        assert len(result.content) == 1
        documentRegisterProgressResponseMCP = DocumentRegisterProgressResponseMCP.model_validate_json(result.content[0].text )
        assert documentRegisterProgressResponseMCP.latestState in ["Under preparation.", "Registration completed.", "Analysis is in progress.", "Analysis completed."]
        count += 1
        
        if documentRegisterProgressResponseMCP.latestState in ["Registration completed.", "The process failed."]:
            break
        if count > 10:
            break
        time.sleep(5)
"""

@pytest.mark.asyncio
async def test_sentence_search_tool_integration(mcp_server):
    """文章検索の単体テスト"""
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "search_sentence", 
            arguments={
                "sentence": "これは最初のパラグラフの文章です。",
                "similarity_threshold": 0.9
            }
        )

    assert len(result.content) == 1
    search_result = SearchResponseMCP.model_validate_json(result.content[0].text )
    assert len(search_result.searchResultEdges.analyzedEdges) >= 2

    assert len(list(filter(lambda x: x.source.sentence == "これは最初のパラグラフの文章です。" and x.target.sentence == "図1はテスト画像です。"  ,search_result.searchResultEdges.analyzedEdges))) >= 1


@pytest.mark.asyncio
async def test_image_search_tool_integration(mcp_server):
    """画像検索の単体テスト"""

    real_file_path = "test_data/test_image1.jpg"
    
    assert os.path.exists(real_file_path), f"テストファイルがありません: {real_file_path}"
    shutil.copy(real_file_path, SHARED_IMAGE_DIR + Path(real_file_path).name)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "search_image", 
            arguments={
                "filename": Path(real_file_path).name,
                "similarity_threshold": 0.85
            }
        )

    assert len(result.content) == 1
    search_result = SearchResponseMCP.model_validate_json(result.content[0].text )
    assert search_result.searchStatusMCP.status == "success"
    assert len(search_result.searchResultEdges.analyzedEdges) >= 2
    assert len(list(filter(lambda x: x.source.sentence == "これは最初のパラグラフの文章です。" and x.target.sentence == "図1はテスト画像です。"  ,search_result.searchResultEdges.analyzedEdges))) >= 1


@pytest.mark.asyncio
async def test_table_search_tool_integration(mcp_server):
    """テーブ検索の単体テスト"""

    real_file_path = "test_data/JAPANESE_TEST_TABLE.tsv"
    
    assert os.path.exists(real_file_path), f"テストファイルがありません: {real_file_path}"
    shutil.copy(real_file_path, SHARED_TABLE_DIR + Path(real_file_path).name)
    
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "search_table", 
            arguments={
                "filename": Path(real_file_path).name,
                "sheetname": "",
                "similarity_threshold": 0.9
            }
        )

    assert len(result.content) == 1
    search_result = SearchResponseMCP.model_validate_json(result.content[0].text )
    assert search_result.searchStatusMCP.status == "success"
    assert len(search_result.searchResultEdges.analyzedEdges) >= 2
    assert len(list(filter(lambda x: x.source.sentence == "これは2番目のパラグラフの文章です。" and x.target.sentence == "表1は、テストデータです。"  ,search_result.searchResultEdges.analyzedEdges))) >= 1

@pytest.mark.asyncio
async def test_prepare_proposition_for_deduction_tool_integration(mcp_server):
    """推論準備の単体テスト"""

    sentenceForDeductionRequestMCP = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[SentenceInfoRequestMCP(sentence="これは最初のパラグラフの文章です。", isNegativeSentence=False)],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="これは2番目のパラグラフの文章です。", isNegativeSentence=False)],
        claimRelations=[]
    )


    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP.model_dump()
            }
        )

    assert len(result.content) == 1
    sentenceForDeductionResponseMCP = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )

    assert sentenceForDeductionResponseMCP.deductionType == 1
    assert sentenceForDeductionResponseMCP.premiseRelations == sentenceForDeductionRequestMCP.premiseRelations
    assert sentenceForDeductionResponseMCP.claimRelations == sentenceForDeductionRequestMCP.claimRelations
    assert len([
        x for x, y in zip(sentenceForDeductionResponseMCP.premiseSentences, sentenceForDeductionRequestMCP.premiseSentences)
        if x.sentenceId != "" and x.sentence == y.sentence and x.isNegativeSentence == y.isNegativeSentence
    ]) == 1

    assert len([
        x for x, y in zip(sentenceForDeductionResponseMCP.claimSentences, sentenceForDeductionRequestMCP.claimSentences)
        if x.sentenceId != "" and x.sentence == y.sentence and x.isNegativeSentence == y.isNegativeSentence
    ]) == 1

    assert list(map(lambda x: x.surfaces, sentenceForDeductionResponseMCP.premiseSentences)) == [[{'surface': 'これは', 'index': 0}, {'surface': 'パラグラフの', 'index': 2}, {'surface': '文章です。', 'index': 3}]]
    assert list(map(lambda x: x.surfaces, sentenceForDeductionResponseMCP.claimSentences)) == [[{'surface': 'これは', 'index': 0}, {'surface': '２番目の', 'index': 1}, {'surface': 'パラグラフの', 'index': 2}, {'surface': '文章です。', 'index': 3}]]


@pytest.mark.asyncio
async def test_add_feature_info_tool_integration(mcp_server):

    sentenceForDeductionRequestMCP = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[SentenceInfoRequestMCP(sentence="図1はテスト画像です。", isNegativeSentence=False)],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="表1は、テストデータです。", isNegativeSentence=False)],
        claimRelations=[]
    )

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP.model_dump()
            }
        )

    sentenceForDeductionResponseMCP = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )
    real_file_path = "test_data/test_image1.jpg"
    shutil.copy(real_file_path, SHARED_IMAGE_DIR + Path(real_file_path).name)
    test_file_path = Path(real_file_path).name
    #with open(real_file_path, "rb") as f:
    #    real_file_bytes = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    #test_file_base64 = base64.b64encode(real_file_bytes)
    feature1 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP.premiseSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = FeatureType.IMAGE.value,
        filepath = test_file_path,        
        sheetname = "",
    )


    featureForDeductionRequestMCP1 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP, featureInfoRequestMCP=feature1)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result1 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP1.model_dump()
            }
        )

    assert len(result.content) == 1
    sentenceForDeductionResponseMCP1 = SentenceForDeductionResponseMCP.model_validate_json(result1.content[0].text )
    assert sentenceForDeductionResponseMCP1.deductionStatus.status == "success"
    assert sentenceForDeductionResponseMCP1.premiseSentences[0].features[0].featureType == 1
    assert sentenceForDeductionResponseMCP1.premiseSentences[0].features[0].url.startswith("http://toposoid-contents-admin-web")

    real_file_path2 = "test_data/JAPANESE_TEST_TABLE.tsv"
    shutil.copy(real_file_path2, SHARED_TABLE_DIR + Path(real_file_path2).name)
    test_file_path2 = Path(real_file_path2).name
    #with open(real_file_path2, "rb") as f:
    #    real_file_bytes2 = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    #test_file_base642 = base64.b64encode(real_file_bytes2)
    feature2 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP.claimSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = 2,
        filepath = test_file_path2,
        sheetname = "",
    )
    

    featureForDeductionRequestMCP2 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP1, featureInfoRequestMCP=feature2)
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result2 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP2.model_dump()
            }
        )

    assert len(result2.content) == 1
    sentenceForDeductionResponseMCP2 = SentenceForDeductionResponseMCP.model_validate_json(result2.content[0].text )
    assert sentenceForDeductionResponseMCP2.deductionStatus.status == "success"
    assert sentenceForDeductionResponseMCP2.claimSentences[0].features[0].featureType == 2
    assert sentenceForDeductionResponseMCP2.claimSentences[0].features[0].url.startswith("http://toposoid-contents-admin-web")
 

@pytest.mark.asyncio
async def test_exec_deduction_only_sentences_tool_integration(mcp_server):

    sentenceForDeductionRequestMCP = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="これは最初のパラグラフの文章です。", isNegativeSentence=False), SentenceInfoRequestMCP(sentence="これは2番目のパラグラフの文章です。", isNegativeSentence=False)],
        claimRelations=[SentenceRelationsRequestMCP(operator="AND", sourceIndex=0, destinationIndex=1)]
    )

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP.model_dump()
            }
        )

    assert len(result.content) == 1
    regulationData = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )    
    regulationDataLeaf = create_knowledge_leaf(regulationData)

    hypothesisData = copy.deepcopy(regulationData)
    hypothesisData.deductionType = 2
    hypothesisDataLeaf = create_knowledge_leaf(regulationData)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result2 = await client.call_tool(
            "exec_deduction", 
            arguments={
                "regulation": regulationDataLeaf.model_dump(),
                "hypothesis": hypothesisDataLeaf.model_dump()
            }
        )

    assert len(result2.content) == 1
    deductionResultMCP = DeductionResultMCP.model_validate_json(result2.content[0].text )    
    assert deductionResultMCP.deductionStatus.status == "success"
    
    assert len(list(filter(lambda x: x.source.status == 'TRIVIAL' and x.target.status == 'TRIVIAL', deductionResultMCP.analyzedEdges))) >= 1


@pytest.mark.asyncio
async def test_combine_tree_tool_integration(mcp_server):

    sentenceForDeductionRequestMCP1 = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="図1はテスト画像です。", isNegativeSentence=False)],
        claimRelations=[]
    )

    sentenceForDeductionRequestMCP2 = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="表1は、テストデータです。", isNegativeSentence=False)],
        claimRelations=[]
    )


    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP1.model_dump()
            }
        )

    sentenceForDeductionResponseMCP1 = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )
    real_file_path = "test_data/test_image1.jpg"
    shutil.copy(real_file_path, SHARED_IMAGE_DIR + Path(real_file_path).name)
    test_file_path = Path(real_file_path).name

    #test_file_name = os.path.basename(real_file_path)
    #with open(real_file_path, "rb") as f:
    #    real_file_bytes = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    #test_file_base64 = base64.b64encode(real_file_bytes)
    feature1 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP1.claimSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = 1,
        filepath = test_file_path,        
        sheetname = "",
    )


    featureForDeductionRequestMCP1 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP1, featureInfoRequestMCP=feature1)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result1 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP1.model_dump()
            }
        )

    assert len(result.content) == 1
    sentenceForDeductionResponseMCP1 = SentenceForDeductionResponseMCP.model_validate_json(result1.content[0].text )
    prepairingKnowledgeLeaf1 = create_knowledge_leaf(sentenceForDeductionResponseMCP1)




    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP2.model_dump()
            }
        )

    sentenceForDeductionResponseMCP2 = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )


    real_file_path2 = "test_data/JAPANESE_TEST_TABLE.tsv"
    shutil.copy(real_file_path2, SHARED_TABLE_DIR + Path(real_file_path2).name)
    test_file_path2 = Path(real_file_path2).name

    #test_file_name2 = os.path.basename(real_file_path2)
    #with open(real_file_path2, "rb") as f:
    #    real_file_bytes2 = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    #test_file_base642 = base64.b64encode(real_file_bytes2)
    feature2 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP2.claimSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = 2,
        filepath = test_file_path2,
        sheetname = "",
    )
    

    featureForDeductionRequestMCP2 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP2, featureInfoRequestMCP=feature2)
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result2 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP2.model_dump()
            }
        )

    assert len(result2.content) == 1
    sentenceForDeductionResponseMCP2 = SentenceForDeductionResponseMCP.model_validate_json(result2.content[0].text )
    prepairingKnowledgeLeaf2 = create_knowledge_leaf(sentenceForDeductionResponseMCP2)


    sentenceForDeductionResponseMCP3 = SentenceForDeductionResponseMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[],
        premiseRelations=[],
        claimSentences=[],
        claimRelations=[],
        deductionStatus=DeductionStatusMCP(status="", message="")
    )

    emptyPrepairingKnowledgeleaf = create_knowledge_leaf(sentenceForDeductionResponseMCP3)

    prepairingKnowledgeTree = combine_knowledge_trees("AND", prepairingKnowledgeLeaf1, prepairingKnowledgeLeaf2)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result4 = await client.call_tool(
            "exec_deduction", 
            arguments={
                "regulation": emptyPrepairingKnowledgeleaf.model_dump(),
                "hypothesis": prepairingKnowledgeTree.model_dump()
            }
        )

    assert(len(result4.content) == 1)
    assert(not result4.is_error)

    deductionResultMCP = DeductionResultMCP.model_validate_json(result4.content[0].text)     
    reasons = list(itertools.chain.from_iterable(list(map(lambda x: x.source.reasons if x.source.status == "TRIVIAL" else [] + x.target.reasons if x.target.status == "TRIVIAL" else [], deductionResultMCP.analyzedEdges))))        
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result5 = await client.call_tool(
            "get_evidence_sentences_and_neighborhood", 
            arguments={
                "knowledgeBaseSideInfoMCPList": [reason.model_dump() for reason in reasons]
            }
        )

    assert(len(result5.content) == 1)
    assert(not result5.is_error)


    
    
    


"""
@pytest.mark.asyncio
async def test_exec_deduction_with_features_tool_integration(mcp_server):

    sentenceForDeductionRequestMCP = SentenceForDeductionRequestMCP(
        deductionType=1, #ルールのつもり
        premiseSentences=[SentenceInfoRequestMCP(sentence="図1はテスト画像です。", isNegativeSentence=False)],
        premiseRelations=[],
        claimSentences=[SentenceInfoRequestMCP(sentence="表1は、テストデータです。", isNegativeSentence=False)],
        claimRelations=[]
    )

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result = await client.call_tool(
            "prepare_proposition_for_deduction", 
            arguments={
                "sentence_for_deduction_request_mcp": sentenceForDeductionRequestMCP.model_dump()
            }
        )

    sentenceForDeductionResponseMCP = SentenceForDeductionResponseMCP.model_validate_json(result.content[0].text )
    real_file_path = "test_data/test_image1.jpg"
    test_file_name = os.path.basename(real_file_path)
    with open(real_file_path, "rb") as f:
        real_file_bytes = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    test_file_base64 = base64.b64encode(real_file_bytes)
    feature1 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP.premiseSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = 1,
        filename = test_file_name,
        filebase64 = test_file_base64,
        sheetname = "",
    )


    featureForDeductionRequestMCP1 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP, featureInfoRequestMCP=feature1)

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result1 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP1.model_dump()
            }
        )

    assert len(result.content) == 1
    sentenceForDeductionResponseMCP1 = SentenceForDeductionResponseMCP.model_validate_json(result1.content[0].text )


    real_file_path2 = "test_data/JAPANESE_TEST_TABLE.tsv"
    test_file_name2 = os.path.basename(real_file_path)
    with open(real_file_path2, "rb") as f:
        real_file_bytes2 = f.read()
        
    # 【重要】バイナリをBase64文字列に変換する
    test_file_base642 = base64.b64encode(real_file_bytes2)
    feature2 = FeatureInfoRequestMCP(
        sentenceId =  sentenceForDeductionResponseMCP.claimSentences[0].sentenceId,
        isWholeSentence = True,
        surfaceIndex = -1,
        featureType = 2,
        filename = test_file_name2,
        filebase64 = test_file_base642,
        sheetname = "",
    )
    

    featureForDeductionRequestMCP2 = FeatureForDeductionRequestMCP(sentenceForDeductionResponseMCP=sentenceForDeductionResponseMCP1, featureInfoRequestMCP=feature2)
    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result2 = await client.call_tool(
            "add_feature_for_deduction", 
            arguments={
                "feature_for_deduction_request_mcp": featureForDeductionRequestMCP2.model_dump()
            }
        )

    assert len(result2.content) == 1
    sentenceForDeductionResponseMCP2 = SentenceForDeductionResponseMCP.model_validate_json(result2.content[0].text )

    regulationData = sentenceForDeductionResponseMCP2

    hypothesisData = copy.deepcopy(sentenceForDeductionResponseMCP2)
    hypothesisData.deductionType = 2

    async with asgi_client(mcp_server, headers=CUSTOM_HEADER) as client:
        result3 = await client.call_tool(
            "exec_deduction", 
            arguments={
                "regulation": regulationData.model_dump(),
                "hypothesis":  hypothesisData.model_dump()
            }
        )

    assert len(result3.content) == 1
    deductionResultMCP = DeductionResultMCP.model_validate_json(result3.content[0].text )    
    assert deductionResultMCP.deductionStatus.status == "success"
"""