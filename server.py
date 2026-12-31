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

import base64
from fastmcp import FastMCP, Context
#from mcp.server.mcpserver import MCPServer, Context
from model import  DocumentUploadResponseMCP , PrepairingKnowledgeLeafMCP, PrepairingKnowledgeNodeMCP, PrepairingKnowledgeTreeMCP, UploadStatusMCP, DocumentRegisterProgressResponseMCP, SearchResponseMCP, SearchStatusMCP, SentenceForDeductionRequestMCP, SentenceForDeductionResponseMCP, FeatureForDeductionRequestMCP, SentenceInfoRequestMCP, SentenceInfoResponseMCP, FeatureInfoRequestMCP, DeductionStatusMCP, FeatureInfoResponseMCP, SentenceRelationsRequestMCP, DeductionResultMCP, AnalyzedEdgeMCP, AnalyzedNodeMCP, KnowledgeBaseSideInfoMCP, MatchedFeatureInfoMCP, EvidenceMCP
from ToposoidCommon.constants import FeatureType, UploadStatusType
from ToposoidCommon.model import DocumentAnalysisResultHistoryRecord, KnowledgeForImage, KnowledgeForTable, KnowledgeRegisterHistoryCount, UploadContentContext, UploadResult, TransversalState, Document, RegisteredDocumentContentResult, InputSentenceForSearch, InputTableForSearch, SearchResultEdges, InputImageForSearch, ImageReference, Reference, TableReference, SingleSentence, PropositionRelation, Knowledge, KnowledgeSentenceSet, AnalyzedEdges, KnowledgeLeaf, KnowledgeTree, TargetProblem, KnowledgeNode, AnalyzedEdge, AnalyzedNode, KnowledgeBaseSideInfo, MatchedFeatureInfo, Evidence
import httpx
import anyio 
import asyncio
from typing import List, Dict
import uuid
from fastmcp.server.dependencies import CurrentHeaders
import os
from pydantic import TypeAdapter
import json
from middleware import ApiTokenMiddleware
from pathlib import Path
import traceback
from datetime import datetime
import ToposoidCommon as tc
LOG = tc.LogUtils(__name__)
from model import (
    # 既存のインポート...
    PrepairingKnowledgeLeafMCP,
    PrepairingKnowledgeNodeMCP,
    PrepairingKnowledgeTreeMCP,
)

SHARED_IMAGE_DIR = "/tmp/inbox/images/"
SHARED_TABLE_DIR = "/tmp/inbox/tables/"

READ_TIMEOUT = 60.0
timeout = httpx.Timeout(5.0, read=READ_TIMEOUT)
mcp = FastMCP("Toposoid-MCP")
mcp_app = mcp.http_app()

# FastMCPのASGIアプリを認証ミドルウェアで包む
app = ApiTokenMiddleware(mcp_app)

async def upload(file_name:str, file_bytes:bytes, featureType:int, transversalState:str):

    # 1. 既存のPydanticモデルを組み立てる
    upload_context = UploadContentContext(featureType=featureType, url="")
    
    # 2. ヘッダー情報の取得（元コードのタプルバグを修正: 末尾のカンマを除去）
    headers = {"X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    
    # 3. 内部で自社REST APIを叩く
    content_type = None
    match featureType:
        case FeatureType.DOCUMENT.value:
            content_type = "application/pdf"
        case FeatureType.IMAGE.value:
            content_type = "application/octet-stream"
        case FeatureType.TABLE.value:
            content_type = None

    files = {"uploadfile": (file_name, file_bytes, content_type)}
    
    async with httpx.AsyncClient() as upload_client:
        host = f"{os.environ['TOPOSOID_FILE_UPLOAD_WEB_HOST']}:{os.environ['TOPOSOID_FILE_UPLOAD_WEB_PORT']}"
        upload_response = await upload_client.post(
            f"http://{host}/upload",
            data=upload_context.model_dump(),  # Pydanticモデルはdict化して渡す
            files=files,
            headers=headers
        )
    return UploadResult.model_validate(upload_response.json())

def get_upload_error_message(uploadResult:UploadResult):
    message = ""
    match uploadResult.status:
        case UploadStatusType.OK.value:
            message = ""
        case UploadStatusType.FOUND_INFECTED_FILE.value:
            message = "An infected file was detected. The file has been deleted."
        case UploadStatusType.SCAN_ERROR.value:
            message = "A problem was detected during the file scan. The file has been deleted."
        case UploadStatusType.FILE_FORMAT_ERROR.value:
            message = "This file format is not supported."
        case UploadStatusType.ORIGINAL_FILE_TRANSFER_ERROR.value:
            message = "File transfer failed."
        case UploadStatusType.CONVERT_ERROR.value:
            message = "File conversion failed."
        case UploadStatusType.CONVERT_FILE_TRANSFER_ERROR.value:
            message = "File transfer failed."
        case _:
            message = "The upload process failed."
    return message

@mcp.tool()
async def search_sentence(
        sentence:str,
        similarity_threshold:float,
        headers: dict = CurrentHeaders()
    ) -> SearchResponseMCP:
    """This API searches the knowledge base for sentences similar to the specified sentence. The search results return sentences with a similarity score equal to or greater than the value specified by `similarity_threshold`. Search results are output as a `SearchResponseMCP`—a structure in a graph-data format—which includes text segments meeting or exceeding a specified similarity threshold, along with any related text, images, or tabular data linked to those segments within the knowledge base.

    Args:
        - sentence: Text you want to search for.
        - similarity_threshold: Similarity threshold. Values equal to or greater than the specified value (0 to 1) are included in the search.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.
    Returns:
        SearchResponseMCP: A structured response containing the analyzed edges (relationships between sentences) and the search status.
                        

    """
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))
    try:
        inputSentenceForSearch = InputSentenceForSearch(sentence=sentence, similarityThreshold=similarity_threshold)
        search_response = await anyio.to_thread.run_sync(_call_sync_searchSentence, inputSentenceForSearch, transversalStateStr)
        searchResultEdges = SearchResultEdges.model_validate(search_response.json())
        LOG.info("[MCP]Text search successful.", transversalState)
        return SearchResponseMCP(searchResultEdges=searchResultEdges, searchStatusMCP=SearchStatusMCP(status="success", message=""))
    except Exception as e:        
        LOG.error(traceback.format_exc(), transversalState)
        return SearchResponseMCP(searchResultEdges=[], searchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))

def _call_sync_searchSentence(
        inputSentenceForSearch: InputSentenceForSearch,
        transversalState: str) -> dict:
    
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    host = f"{os.environ['TOPOSOID_EASY_SEARCH_WEB_HOST']}:{os.environ['TOPOSOID_EASY_SEARCH_WEB_PORT']}"
    url = f"http://{host}/searchSentence"
    with httpx.Client(timeout=timeout) as client:        
        search_response = client.post(
            url,
            json=inputSentenceForSearch.model_dump(),
            headers=headers
        )            
        return search_response


def move_to_used(p: Path) -> Path:
    if SHARED_IMAGE_DIR in str(p.absolute):
        os.makedirs(SHARED_IMAGE_DIR + "used", exist_ok=True)
        dest = SHARED_IMAGE_DIR + "used/" + f"{datetime.now():%Y%m%d-%H%M%S}_{p.name}"    
    elif SHARED_TABLE_DIR in str(p.absolute):
        os.makedirs(SHARED_TABLE_DIR + "used", exist_ok=True)
        dest = SHARED_TABLE_DIR + "used/" + f"{datetime.now():%Y%m%d-%H%M%S}_{p.name}"    
    else:
        raise Exception("An unexpected file path was specified.")
    p.rename(dest)  # 同じマウントの中なので rename で移せる
    return dest


@mcp.tool()
async def search_image(
    filename: str,    
    similarity_threshold:float,  
    headers: dict = CurrentHeaders()  
) -> SearchResponseMCP:
    """This API searches the knowledge base for images similar to the specified image. The search results return images with a similarity score equal to or greater than the value specified by `similarity_threshold`. Search results are output as a `SearchResponseMCP`—a structure in a graph-data format—which includes image segments meeting or exceeding a specified similarity threshold, along with any related text, images, or tabular data linked to those segments within the knowledge base. Once a file has been successfully processed during the search process, it is automatically moved to the `used` directory.

    Args:
        - filename: The name of the image file to be uploaded (including the file extension). You may also specify a relative path, starting from the `inbox_images` directory located directly within the working folder (`toposoid/ai_workspace`). Once processing is successfully completed, the file will be automatically moved to the `used` directory.
        - similarity_threshold: Similarity threshold. Values equal to or greater than the specified value (0 to 1) are included in the search.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.
    
    Returns:
        SearchResponseMCP: A structured response containing the analyzed edges (relationships between sentences) and the search status.
    """    
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))
    try:
        try:
            with open(SHARED_IMAGE_DIR+filename, "rb") as f:
                file_bytes: bytes = f.read()            
        except Exception as e:
            LOG.error(traceback.format_exc(), transversalState)
            return SearchResponseMCP(searchResultEdges=[], usearchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))
        
        
        uploadResult:UploadResult = await upload(Path(SHARED_IMAGE_DIR+filename).name, file_bytes, FeatureType.IMAGE.value, transversalStateStr)
        message = get_upload_error_message(uploadResult)
        if not message == "":
            LOG.error(message, transversalState)
            return SearchResponseMCP(searchResultEdges=[], usearchStatusMCP=SearchStatusMCP(status="failure", message=message))
        
        #ファイルの削除
        #Path(SHARED_IMAGE_DIR+file_path).unlink() 
        #ファイルの移動に変更
        move_to_used(Path(SHARED_IMAGE_DIR+filename))

        reference = Reference(url=uploadResult.url, surface="", surfaceIndex=-1, isWholeSentence=True, originalUrlOrReference="", metaInformations=[])
        imageReference = ImageReference(reference=reference, x=0,y=0, width=0, height=0)
        inputImageForSearch = InputImageForSearch(imageReference=imageReference, similarityThreshold=similarity_threshold)        
        search_response = await anyio.to_thread.run_sync(_call_sync_searchImage, inputImageForSearch, transversalStateStr)
        searchResultEdges = SearchResultEdges.model_validate(search_response.json())
        LOG.info("[MCP]Image search successful.", transversalState)
        return SearchResponseMCP(searchResultEdges=searchResultEdges, searchStatusMCP=SearchStatusMCP(status="success", message=""))
    
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return SearchResponseMCP(searchResultEdges=[], searchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))


def _call_sync_searchImage(
        inputImageForSearch: InputImageForSearch,
        transversalState: str) -> dict:
    
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    host = f"{os.environ['TOPOSOID_EASY_SEARCH_WEB_HOST']}:{os.environ['TOPOSOID_EASY_SEARCH_WEB_PORT']}"
    url = f"http://{host}/searchImage"
    with httpx.Client(timeout=timeout) as client:        
        search_response = client.post(
            url,
            json=inputImageForSearch.model_dump(),
            headers=headers
        )            
        return search_response



@mcp.tool()
async def search_table(
    filename: str,
    sheetname: str,
    similarity_threshold:float ,
    headers: dict = CurrentHeaders()
) -> SearchResponseMCP:
    """This API searches the knowledge base for tabular datas similar to the specified tabular data(csv, tsv, xlsx, xls). The search results return tabular data with a similarity score equal to or greater than the value specified by `similarity_threshold`. Search results are output as a `SearchResponseMCP`—a structure in a graph-data format—which includes image segments meeting or exceeding a specified similarity threshold, along with any related text, images, or tabular data linked to those segments within the knowledge base. Once a file has been successfully processed during the search process, it is automatically moved to the `used` directory.

    Args:
        - filename: The name (including the file extension) of the tabular file (CSV, TSV, XLSX, or XLS) to be uploaded. You may also specify a relative path, starting from the `inbox_images` directory located directly within the working folder (`toposoid/ai_workspace`). Once processing is successfully completed, the file will be automatically moved to the `used` directory.
        - similarity_threshold: Similarity threshold. Values equal to or greater than the specified value (0 to 1) are included in the search.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.
    
    Returns:
        SearchResponseMCP: A structured response containing the analyzed edges (relationships between sentences) and the search status.

    """    
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))
    try:
        try:
            with open(SHARED_TABLE_DIR+filename, "rb") as f:
                file_bytes: bytes = f.read()            
        except Exception as e:
            LOG.error(traceback.format_exc(), transversalState)
            return SearchResponseMCP(searchResultEdges=[], usearchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))

        uploadResult:UploadResult = await upload(Path(SHARED_TABLE_DIR+filename).name, file_bytes, FeatureType.TABLE.value, transversalStateStr)
        message = get_upload_error_message(uploadResult)
        if not message == "":
            LOG.error(message, transversalState)
            return SearchResponseMCP(searchResultEdges=[], usearchStatusMCP=SearchStatusMCP(status="failure", message=message))

        #ファイルの削除
        #Path(SHARED_TABLE_DIR+file_path).unlink() 
        #ファイルの移動に変更
        move_to_used(Path(SHARED_TABLE_DIR+filename))

        reference = Reference(url=uploadResult.url, surface="", surfaceIndex=-1, isWholeSentence=True, originalUrlOrReference="", metaInformations=[])
        tableReference = TableReference(reference=reference, sheetNameForExcel=sheetname)
        inputTableForSearch = InputTableForSearch(tableReference=tableReference, similarityThreshold=similarity_threshold)
        
        search_response = await anyio.to_thread.run_sync(_call_sync_searchTable, inputTableForSearch, transversalStateStr)
        searchResultEdges = SearchResultEdges.model_validate(search_response.json())
        LOG.info("[MCP]Table search successful.", transversalState)
        return SearchResponseMCP(searchResultEdges=searchResultEdges, searchStatusMCP=SearchStatusMCP(status="success", message=""))
    
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return SearchResponseMCP(searchResultEdges=[], searchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))


def _call_sync_searchTable(
        inputTableForSearch: InputTableForSearch,
        transversalState: str) -> dict:
    
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    host = f"{os.environ['TOPOSOID_EASY_SEARCH_WEB_HOST']}:{os.environ['TOPOSOID_EASY_SEARCH_WEB_PORT']}"
    url = f"http://{host}/searchTable"
    with httpx.Client(timeout=timeout) as client:        
        search_response = client.post(
            url,
            json=inputTableForSearch.model_dump(),
            headers=headers
        )            
        return search_response


#---------------------------------------------------------------------------------------------------

@mcp.tool()
async def prepare_proposition_for_deduction(
    sentence_for_deduction_request_mcp:SentenceForDeductionRequestMCP,
    headers: dict = CurrentHeaders()) -> SentenceForDeductionResponseMCP:
    """This API breaks down propositions into premises and claims, returning a structured input format derived from text data that is required for logical deduction. You can use `add_feature_for_deduction` to incorporate additional data, such as images or tabular information, into this structure. For `deductionType`, specify `1` for propositions that must be true for the purpose of the inference, and `2` for all others. The former should be set as a `regulation` in the `exec_deduction` API, while the latter should be set as a `hypothesis` in the same API.

    Args:
        - sentence_for_deduction_request_mcp: Proposition data containing premise and claim sentences and their logical relations. 
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        The analyzed and structured proposition data for deduction.
    """    
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))    
    try:
        #transversalState = TransversalState(userId="oss-user", username="guest", roleId=0, csrfToken="").model_dump_json() 
        
        #sentenceごとにidをつけてsplitし、SentenceInfoResponseMCPに整える。これをPremiseとClaimで行って、最終的にSentenceForDeductionResponseMCPの形式で返す
        premiseSentences:List[SentenceInfoResponseMCP]= await asyncio.gather(*(convert_sentence_info(x, transversalStateStr) for x in sentence_for_deduction_request_mcp.premiseSentences))
        claimSentences:List[SentenceInfoResponseMCP] = await asyncio.gather(*(convert_sentence_info(x, transversalStateStr) for x in sentence_for_deduction_request_mcp.claimSentences))
        LOG.info("[MCP] prepare_proposition_for_deduction is successful.", transversalState)
        return SentenceForDeductionResponseMCP( 
            deductionType=sentence_for_deduction_request_mcp.deductionType,
            premiseSentences = premiseSentences,
            premiseRelations = sentence_for_deduction_request_mcp.premiseRelations,
            claimSentences = claimSentences,
            claimRelations = sentence_for_deduction_request_mcp.claimRelations,
            deductionStatus = DeductionStatusMCP(status="success", message="")
        )
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return SentenceForDeductionResponseMCP( 
            deductionType=sentence_for_deduction_request_mcp.deductionType,
            premiseSentences = sentence_for_deduction_request_mcp.premiseSentences,
            premiseRelations = sentence_for_deduction_request_mcp.premiseRelations,
            claimSentences = sentence_for_deduction_request_mcp.claimSentences,
            claimRelations = sentence_for_deduction_request_mcp.claimRelations,
            deductionStatus = DeductionStatusMCP(status="failure", message=str(e))
        )

async def convert_sentence_info(sentenceInfoRequestMCP:SentenceInfoRequestMCP, transversalState) -> SentenceInfoResponseMCP:

    surfaces = await anyio.to_thread.run_sync(_call_sync_split_sentence, sentenceInfoRequestMCP.sentence, transversalState)

    return SentenceInfoResponseMCP(
        sentenceId = str(uuid.uuid4()),
        sentence = sentenceInfoRequestMCP.sentence,
        isNegativeSentence = sentenceInfoRequestMCP.isNegativeSentence,
        surfaces= surfaces,
        features = []      
    )


def _call_sync_split_sentence(sentence:str, transversalState:str) -> List[str]:
    
    #英語なのか日本語なのかを見分ける必要がある。
    #detected_language:DetectedLanguage = LangUtils.detectLangage(sentence)
    single_sentence = SingleSentence(sentence=sentence)        
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    #host = "toposoid-sentence-parser-japanese-web:9001" if detected_language.lang == "ja_JP" else "toposoid-sentence-parser-english-web:9007"
    host = f"{os.environ['TOPOSOID_KNOWLEDGE_REGISTER_WEB_HOST']}:{os.environ['TOPOSOID_KNOWLEDGE_REGISTER_WEB_PORT']}"
    url = f"http://{host}/split"
    with httpx.Client(timeout=timeout) as client:        
        split_response = client.post(
            url,
            json=single_sentence.model_dump(),
            headers=headers
        )            

    return sorted(split_response.json(), key=lambda x: x['index'])

    


@mcp.tool()
async def add_feature_for_deduction(
    feature_for_deduction_request_mcp:FeatureForDeductionRequestMCP,
    headers: dict = CurrentHeaders()) -> SentenceForDeductionResponseMCP:
    """Add an image or tabular-data feature to prepared deduction data. Before calling this tool, call `prepare_proposition_for_deduction` to create the structured deduction data. A feature can be associated with either an entire sentence or a specific element in its `surfaces` list. This tool adds one feature per call. To add multiple features, call this tool repeatedly, passing the response from the previous call as `sentenceForDeductionResponseMCP`.

    Args:
        - featureForDeductionRequestMCP: The prepared deduction data and the feature to add. Use a `sentenceId` contained in the prepared deduction data. When associating the feature with an entire sentence, set `isWholeSentence` to `True` and `surfaceIndex` to `-1`. Otherwise, set `isWholeSentence` to `False` and specify the target index in the sentence's `surfaces` list.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        The updated deduction data containing the added feature and its temporary URL.

    """    
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))    
    try:
        featureInfoRequestMCP = feature_for_deduction_request_mcp.featureInfoRequestMCP        
        #まず、FeatureInfoRequestMCP
        premiseSentences:List[SentenceInfoResponseMCP] = await asyncio.gather(*(add_feature_info(x, featureInfoRequestMCP, transversalStateStr) for x in feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.premiseSentences))    
        claimSentences:List[SentenceInfoResponseMCP] = await asyncio.gather(*(add_feature_info(x, featureInfoRequestMCP, transversalStateStr) for x in feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.claimSentences))

        LOG.info("[MCP] add_feature_for_deduction is successful.", transversalState)
        return SentenceForDeductionResponseMCP( 
            deductionType=feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.deductionType,
            premiseSentences = premiseSentences,
            premiseRelations = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.premiseRelations,
            claimSentences = claimSentences,
            claimRelations = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.claimRelations,
            deductionStatus = DeductionStatusMCP(status="success", message="")            
        )
        
        #return featureForDeductionRequestMCP.sentenceForDeductionResponseMCP
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return SentenceForDeductionResponseMCP( 
            deductionType=feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.deductionType,
            premiseSentences = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.premiseSentences,
            premiseRelations = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.premiseRelations,
            claimSentences = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCPclaimSentences,
            claimRelations = feature_for_deduction_request_mcp.sentenceForDeductionResponseMCP.claimRelations,            
            deductionStatus = DeductionStatusMCP(status="failure", message=str(e))
        )


async def add_feature_info(sentenceInfoResponseMCP:SentenceInfoResponseMCP, featureInfoRequestMCP:FeatureInfoRequestMCP, transversalStateStr:str) -> SentenceInfoResponseMCP:
    #処理対象以外は、処理しない。
    if not sentenceInfoResponseMCP.sentenceId == featureInfoRequestMCP.sentenceId: return sentenceInfoResponseMCP

    """
    FeatureInfoRequestMCPから、FeatureInfoResponseMCPを作成する。
    """

    #まずファイルをアップロードして、urlを確定させる。
    try:
        if featureInfoRequestMCP.featureType == FeatureType.IMAGE.value:
            filepath = SHARED_IMAGE_DIR+featureInfoRequestMCP.filepath
        elif featureInfoRequestMCP.featureType == FeatureType.TABLE.value:
            filepath = SHARED_TABLE_DIR+featureInfoRequestMCP.filepath
        else:
            raise Exception("An invalid FeatureType was specified. FeatureType:" + str(featureInfoRequestMCP.featureType))
        
        with open(filepath, "rb") as f:
            file_bytes: bytes = f.read()            
    except Exception as e:
        LOG.error(traceback.format_exc(), TransversalState.parse_raw(transversalStateStr.replace("'", "\"")))
        return SearchResponseMCP(searchResultEdges=[], usearchStatusMCP=SearchStatusMCP(status="failure", message=str(e)))        
    
    uploadResult:UploadResult = await upload(Path(filepath).name, file_bytes, featureInfoRequestMCP.featureType, transversalStateStr)
    message = get_upload_error_message(uploadResult)
    if not message == "":
        raise Exception(message)

    move_to_used(Path(filepath))

    feature = FeatureInfoResponseMCP(
        sentenceId = featureInfoRequestMCP.sentenceId,
        isWholeSentence = featureInfoRequestMCP.isWholeSentence,
        surfaceIndex =  featureInfoRequestMCP.surfaceIndex,
        featureType = featureInfoRequestMCP.featureType,
        url = uploadResult.url,
        sheetname = featureInfoRequestMCP.sheetname
    )

    #TODO:既存のfeatureとバッティングしていないかチェックする。
    sentenceInfoResponseMCP.features.append(feature)    
    return sentenceInfoResponseMCP

#---------------------------------------------------------------------------------------------------


def convert_relation(sentenceRelationsRequestMCP: SentenceRelationsRequestMCP) -> List[PropositionRelation]:
    return PropositionRelation(operator=sentenceRelationsRequestMCP.operator,sourceIndex=sentenceRelationsRequestMCP.sourceIndex, destinationIndex=sentenceRelationsRequestMCP.destinationIndex)


def convert_image(featureInfoResponseMCP:FeatureInfoResponseMCP, surfaces:List[Dict]) -> KnowledgeForImage | None:
    if not featureInfoResponseMCP.featureType == FeatureType.IMAGE.value: return None

    surfaces = list(filter(lambda x: x["index"] == featureInfoResponseMCP.surfaceIndex, surfaces))
    surface = surfaces[0] if len(surfaces) > 0 else ""
    reference = Reference(
        url = featureInfoResponseMCP.url, 
        surface = surface, 
        surfaceIndex=featureInfoResponseMCP.surfaceIndex, 
        isWholeSentence=featureInfoResponseMCP.isWholeSentence, 
        originalUrlOrReference="",
        metaInformations=[])

    imageReference = ImageReference(
        reference=reference,
        x = 0,
        y = 0,
        width = 0,
        height =0
    )
    return KnowledgeForImage(id="", imageReference= imageReference)
    
def convert_table(featureInfoResponseMCP:FeatureInfoResponseMCP, surfaces:List[Dict]) -> KnowledgeForTable | None:
    if not featureInfoResponseMCP.featureType == FeatureType.TABLE.value: return None

    surfaces = list(filter(lambda x: x["index"] == featureInfoResponseMCP.surfaceIndex, surfaces))
    surface = surfaces[0] if len(surfaces) > 0 else ""
    reference = Reference(
        url = featureInfoResponseMCP.url, 
        surface = surface, 
        surfaceIndex=featureInfoResponseMCP.surfaceIndex, 
        isWholeSentence=featureInfoResponseMCP.isWholeSentence, 
        originalUrlOrReference="",
        metaInformations=[])

    tableReference = TableReference(
        reference=reference,
        sheetNameForExcel=featureInfoResponseMCP.sheetname
    )
    return KnowledgeForTable(id="", tableReference= tableReference)
    

def convert_knowledge(sentenceInfoResponseMCP:SentenceInfoResponseMCP) -> List[Knowledge]:

    return Knowledge(
       sentence=sentenceInfoResponseMCP.sentence,
       lang="",
       isNegativeSentence=sentenceInfoResponseMCP.isNegativeSentence,
       extentInfoJson = "{}",
       knowledgeForImages=list(filter(lambda x: x is not None, list(map(lambda x: convert_image(x, sentenceInfoResponseMCP.surfaces) , sentenceInfoResponseMCP.features)))),
       knowledgeForTables=list(filter(lambda x: x is not None, list(map(lambda x: convert_table(x, sentenceInfoResponseMCP.surfaces) , sentenceInfoResponseMCP.features))))
    )

def convert_matched_feature_info(matchedFeatureInfoList:List[MatchedFeatureInfo]) -> List[MatchedFeatureInfoMCP]:
    return list(map(lambda x: MatchedFeatureInfoMCP(featureId=x.featureId, featureType=x.featureType, similarity=x.similarity), matchedFeatureInfoList))

def convert_knowledgebase_side_info(knowledgeBaseSideInfoList:List[KnowledgeBaseSideInfo]) -> List[KnowledgeBaseSideInfoMCP]:
    return list(map(lambda x: KnowledgeBaseSideInfoMCP(propositionId=x.propositionId, sentenceId=x.sentenceId, featureInfoList=convert_matched_feature_info(x.featureInfoList), deductionUnits=x.deductionUnits, isNegativeMeaning=x.isNegativeMeaning), knowledgeBaseSideInfoList))

def convert_analyzed_node(analyzedNode:AnalyzedNode) -> AnalyzedNodeMCP:
    return AnalyzedNodeMCP(sentence=analyzedNode.sentence, assignment=analyzedNode.assignment, reasons=convert_knowledgebase_side_info(analyzedNode.reasons), status=analyzedNode.status, isNegativeSentence=analyzedNode.isNegativeSentence)

def convert_analyze_edges(analyzedEdges:List[AnalyzedEdge]) -> List[AnalyzedEdgeMCP]:
    return list(map(lambda x: AnalyzedEdgeMCP(source=convert_analyzed_node(x.source), target=convert_analyzed_node(x.target),value=x.value), analyzedEdges))


@mcp.tool()
async def exec_deduction(
    regulation:PrepairingKnowledgeTreeMCP, 
    hypothesis:PrepairingKnowledgeTreeMCP,
    headers: dict = CurrentHeaders()) -> DeductionResultMCP:
    """Execute deduction using prepared `regulation` and `hypothesis` data. This API finds a combination that keeps the propositions defined in `regulation` true, while making the propositions defined in `hypothesis` true to the greatest extent possible. In this process, any propositions that align with the registered knowledge are treated as true by default. Before calling this tool, prepare both arguments by calling `prepare_proposition_for_deduction`. If features such as images or tabular data are required, add them by calling `add_feature_for_deduction` before executing the deduction. Furthermore, when converting to an argument type, if the type is `SentenceForDeductionResponseMCP`, use `create_knowledge_leaf` to generate a `PrepairingKnowledgeLeafMCP` object and pass it as the argument. If you are constructing a type by combining multiple `SentenceForDeductionResponseMCP` instances using logical operators, use `combine_knowledge_trees` and pass the resulting `PrepairingKnowledgeTreeMCP` object as the argument.
    Note: The `regulation` field can be left empty; however, if you do so, please ensure that the data described below is assigned to `regulation`.

        SentenceForDeductionResponseMCP(
            deductionType=1,
            premiseSentences=[],
            premiseRelations=[],
            claimSentences=[],
            claimRelations=[],
            deductionStatus=DeductionStatusMCP(status="", message="")
         )

    Args:
        - regulation: Structured proposition data representing the rules, facts, or conditions used as the basis for the deduction.
        - hypothesis: Structured proposition data representing the hypothesis to be evaluated against the regulation.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        The deduction result containing the analyzed edges and the processing
        status. If `deductionStatus.status` is `failure`, refer to
        `deductionStatus.message` for the error details.

    """    

    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))    

    try:
        regulationTree = convert_preparing_knowledge_tree(regulation)        
        hypothesisTree = convert_preparing_knowledge_tree(hypothesis)
        targetProblem = TargetProblem(regulation=regulationTree, hypothesis=hypothesisTree) 
        #transversalState = TransversalState(userId="oss-user", username="guest", roleId=0, csrfToken="").model_dump_json() 
        #host = "toposoid-component-dispatcher-web:9004"
        host = f"{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_HOST']}:{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_PORT']}"
        headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalStateStr}
        url = f"http://{host}/analyzeKnowledgeTree"
        with httpx.Client(timeout=timeout) as client:        
            deduction_response = client.post(
                url,
                json=targetProblem.model_dump(),
                headers=headers
            )            
        if deduction_response.status_code == 200:
            analyzedEdges = AnalyzedEdges.model_validate(deduction_response.json())
            LOG.info("[MCP] exec_deduction is successful.", transversalState)
            return DeductionResultMCP(analyzedEdges=convert_analyze_edges(analyzedEdges.analyzedEdges), deductionStatus=DeductionStatusMCP(status="success", message=""))
        else:   
            LOG.error(str("status_code:") + str(deduction_response.status_code), transversalState)         
            return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message=str("status_code:") + str(deduction_response.status_code)))    
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message=str(e)))



@mcp.tool()
def create_knowledge_leaf(
    sentenceForDeductionResponseMCP: SentenceForDeductionResponseMCP
    ) -> PrepairingKnowledgeLeafMCP:
    """ This supports the data conversion of the `regulation` and `hypothesis` arguments used in `exec_deduction`. While `exec_deduction` requires propositions to be set, the `sentenceForDeductionResponseMCP` object—generated via `add_feature_for_deduction` and `prepare_proposition_for_deduction`—serves as the minimal propositional unit; this can be converted into a `PrepairingKnowledgeLeafMCP` type using `create_knowledge_leaf`. Since the `PrepairingKnowledgeTreeMCP` type is defined as `Union[PrepairingKnowledgeNodeMCP, PrepairingKnowledgeLeafMCP]`, it can be handled as a `PrepairingKnowledgeTreeMCP`. Furthermore, the `PrepairingKnowledgeLeafMCP` objects obtained as output from this function can be combined to form larger propositions. For more details, please refer to `combine_knowledge_trees`.

        Args:
            - sentenceForDeductionResponseMCP: The object—generated via `add_feature_for_deduction` and `prepare_proposition_for_deduction`—serves as the minimal propositional unit.

        Returns:
            An object obtained by converting `SentenceForDeductionResponseMCP` into a `PrepairingKnowledgeLeafMCP` type.            
    """  
    return PrepairingKnowledgeLeafMCP(leaf=sentenceForDeductionResponseMCP)
    

@mcp.tool()
def combine_knowledge_trees(    
    operator: str,
    left_tree: PrepairingKnowledgeTreeMCP,
    right_tree: PrepairingKnowledgeTreeMCP,
    ) -> PrepairingKnowledgeTreeMCP:    
    """ This feature supports data transformation for the `regulation` and `hypothesis` arguments used in `exec_deduction`. Since `exec_deduction` requires a proposition to be specified, you can combine two objects—generated via `create_knowledge_leaf` or this function, `combine_knowledge_trees`—using either an AND or an OR operation. By repeating this process, you can construct a more complex proposition to pass as an argument to `exec_deduction`.

        Args:
            - right_tree: `AND` or `OR`
            - left_tree: Objects generated via `create_knowledge_leaf` and `combine_knowledge_trees`
            - right_tree: Objects generated via `create_knowledge_leaf` and `combine_knowledge_trees`

        Returns:
            A PrepairingKnowledgeTreeMCP object obtained by combining left_tree and right_tree using a logical operator.
    """  

    return PrepairingKnowledgeNodeMCP(
        operator=operator,
        knowledgeLeft=left_tree,
        knowledgeRight=right_tree,
    )


def convert_sentence_set(
    source: SentenceForDeductionResponseMCP,
) -> KnowledgeSentenceSet:
    return KnowledgeSentenceSet(
        premiseList=[
            convert_knowledge(sentence)
            for sentence in source.premiseSentences
        ],
        premiseLogicRelation=[
            convert_relation(relation)
            for relation in source.premiseRelations
        ],
        claimList=[
            convert_knowledge(sentence)
            for sentence in source.claimSentences
        ],
        claimLogicRelation=[
            convert_relation(relation)
            for relation in source.claimRelations
        ],
    )

def convert_preparing_knowledge_tree(
    tree: PrepairingKnowledgeTreeMCP,
) -> KnowledgeTree:
    if isinstance(tree, PrepairingKnowledgeLeafMCP):
        return KnowledgeLeaf(
            leaf=convert_sentence_set(tree.leaf)
        )

    if isinstance(tree, PrepairingKnowledgeNodeMCP):
        return KnowledgeNode(
            operator=tree.operator,
            knowledgeLeft=convert_preparing_knowledge_tree(
                tree.knowledgeLeft
            ),
            knowledgeRight=convert_preparing_knowledge_tree(
                tree.knowledgeRight
            ),
        )

    raise TypeError(
        f"Unsupported preparing knowledge tree type: {type(tree)!r}"
    )

def reconvert_matched_feature_info(matchedFeatureInfoList:List[MatchedFeatureInfoMCP]) -> List[MatchedFeatureInfo]:
    return list(map(lambda x: MatchedFeatureInfo(featureId=x.featureId, featureType=x.featureType, similarity=x.similarity), matchedFeatureInfoList))

def reconvert_knowledgebase_side_info(knowledgeBaseSideInfoList:List[KnowledgeBaseSideInfoMCP]) -> List[KnowledgeBaseSideInfo]:
    return list(map(lambda x: KnowledgeBaseSideInfo(propositionId=x.propositionId, sentenceId=x.sentenceId, featureInfoList=reconvert_matched_feature_info(x.featureInfoList), deductionUnits=x.deductionUnits, isNegativeMeaning=x.isNegativeMeaning), knowledgeBaseSideInfoList))

def convert_evidences(evidences:List[Evidence]) -> List[EvidenceMCP]:
    return list(map(lambda x: Evidence(documentId=x.documentId, filename=x.filename, sentences=x.sentences, images=x.images, tables=x.tables), evidences))


@mcp.tool()
def get_evidence_sentences_and_neighborhood(
    knowledgeBaseSideInfoMCPList:List[KnowledgeBaseSideInfoMCP], 
    headers: dict = CurrentHeaders()) -> List[EvidenceMCP]:
    """If the result of the inference performed by `exec_deduction` is a proposition that is consistent with the knowledge base, this function can be used to retrieve the details of the matching data.

    Args:
        - knowledgeBaseSideInfoMCPList: The contents of the `reasons` field within the `AnalyzedNodeMCP` object, which is included in the response from `exec_deduction`.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        The updated deduction data containing the added feature and its temporary URL.

    """    
    transversalStateStr = headers["x_toposoid_transversal_state"]
    transversalState = TransversalState.parse_raw(transversalStateStr.replace("'", "\""))    

    try:
        knowledgeBaseSideInfoList = reconvert_knowledgebase_side_info(knowledgeBaseSideInfoMCPList)    
        host = f"{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_HOST']}:{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_PORT']}"
        headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalStateStr}
        url = f"http://{host}/getEvidenceSentenceAndNeighborhood"
        json_dict = [knowledgeBaseSideInfo.model_dump() for knowledgeBaseSideInfo in knowledgeBaseSideInfoList]
        with httpx.Client(timeout=timeout) as client:        
            response = client.post(
                url,
                json=json_dict,
                headers=headers
            )      

        adapter = TypeAdapter(list[Evidence])
        evidences: list[Evidence] = adapter.validate_python(response.json())      
        LOG.info("[MCP] get_evidence_sentences_and_neighborhood is successful.", transversalState)
        return convert_evidences(evidences)
    except Exception as e:
        LOG.error(traceback.format_exc(), transversalState)
        return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message=str(e)))
 

"""
@mcp.tool()
def get_final_json(tree_id: str) -> str:
    
    #3. 指定したIDのTreeの最終的なJSON構造（Scala APIにそのまま投げられる形）を返します。
    
    if tree_id not in TREE_CACHE:
        return "エラー: 指定された ID が見つかりません。"
    
    tree_data = TREE_CACHE[tree_id]
    # PydanticモデルをJSON文字列に変換 (Scala側がtypeフィールドを嫌う場合は、exclude_none等で調整してください)
    return tree_data.model_dump_json(indent=2)
"""

"""
@mcp.tool()
async def exec_deduction(
    regulation:SentenceForDeductionResponseMCP, 
    hypothesis:SentenceForDeductionResponseMCP,
    headers: dict = CurrentHeaders()) -> DeductionResultMCP:
    Execute deduction using prepared `regulation` and `hypothesis` data. This API finds a combination that keeps the propositions defined in `regulation` true, while making the propositions defined in `hypothesis` true to the greatest extent possible. In this process, any propositions that align with the registered knowledge are treated as true by default. Before calling this tool, prepare both arguments by calling `prepare_proposition_for_deduction`. If features such as images or tabular data are required, add them by calling `add_feature_for_deduction` before executing the deduction. 
    
    Args:
        - regulation: Structured proposition data representing the rules, facts, or conditions used as the basis for the deduction.
        - hypothesis: Structured proposition data representing the hypothesis to be evaluated against the regulation.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        The deduction result containing the analyzed edges and the processing
        status. If `deductionStatus.status` is `failure`, refer to
        `deductionStatus.message` for the error details.
    
    try:
        transversalState = headers["x_toposoid_transversal_state"]
        if not regulation.deductionType == 1: 
            return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message="The `deductionType` in `regulation` is not 1."))

        if not hypothesis.deductionType == 2: 
            return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message="The `deductionType` in `hypothesis` is not 2."))

        regulationKnowledgeSentenceSet =KnowledgeSentenceSet(
            premiseList = list(map(lambda x: convert_knowledge(x), regulation.premiseSentences)),
            premiseLogicRelation =list(map(lambda x: convert_relation(x), regulation.premiseRelations)), 
            claimList = list(map(lambda x: convert_knowledge(x), regulation.claimSentences)), 
            claimLogicRelation=list(map(lambda x: convert_relation(x), regulation.claimRelations)), 
        )
        
        hypothesisKnowledgeSentenceSet =KnowledgeSentenceSet(
            premiseList = list(map(lambda x: convert_knowledge(x), hypothesis.premiseSentences)),
            premiseLogicRelation =list(map(lambda x: convert_relation(x), hypothesis.premiseRelations)), 
            claimList = list(map(lambda x: convert_knowledge(x), hypothesis.claimSentences)), 
            claimLogicRelation=list(map(lambda x: convert_relation(x), hypothesis.claimRelations)), 
        )

        regulationTree = KnowledgeTree(KnowledgeLeaf(leaf=regulationKnowledgeSentenceSet))
        hypothesisTree = KnowledgeTree(KnowledgeLeaf(leaf=hypothesisKnowledgeSentenceSet))

        targetProblem = TargetProblem(regulation=regulationTree, hypothesis=hypothesisTree) 
        #transversalState = TransversalState(userId="oss-user", username="guest", roleId=0, csrfToken="").model_dump_json() 
        #host = "toposoid-component-dispatcher-web:9004"
        host = f"{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_HOST']}:{os.environ['TOPOSOID_COMPONENT_DISPATCHER_WEB_PORT']}"
        headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
        url = f"http://{host}/analyzeKnowledgeTree"
        with httpx.Client(timeout=timeout) as client:        
            deduction_response = client.post(
                url,
                json=targetProblem.model_dump(),
                headers=headers
            )            

        return DeductionResultMCP(analyzedEdges=AnalyzedEdges.model_validate(deduction_response.json()).analyzedEdges, deductionStatus=DeductionStatusMCP(status="success", message=""))
    except Exception as e:
        return DeductionResultMCP(analyzedEdges=[], deductionStatus=DeductionStatusMCP(status="failure", message=str(e)))
"""        

'''
@mcp.tool()
async def upload_document(    
    file_name: str,
    file_base64: str,
    headers: dict = CurrentHeaders()
) -> DocumentUploadResponseMCP:
    """Upload a PDF file to Toposoid. This API returns a response after checking the uploaded file. Subsequently, the process continues with document analysis, and the content is registered into the Toposoid system's knowledge base on a paragraph-by-paragraph basis. Since processing large files takes time, you can check the progress of the operation by using the separate API: `get_document_registration_progress`.        
    
    Args:
        - file_name: Name of the PDF file to be uploaded (including the file extension).
        - file_base64: A string consisting of the binary data of a PDF file encoded in Base64.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.

    Returns:
        DocumentUploadResponseMCP: An object representing the upload result. It contains the following information.
            - documentId (str): A unique identifier (ID) for a saved document.
            - uploadStatusMCP (UploadStatusMCP): Details of the processing status.
                - status (str): Processing result. "success" if successful, "failure" if it fails.
                - statusCode (int): Error codes related to uploads.
                - message (str): Detailed system message. An empty string in the case of successful completion.
    """

    try:

        transversalState = headers["x_toposoid_transversal_state"]

        # 受け取ったBase64文字列を、本物のバイナリ（bytes）にデコードする
        try:
            file_bytes = base64.b64decode(file_base64)
        except Exception as e:
            return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=6, message=str(e)))
        
        uploadResult:UploadResult = await upload(file_name, file_bytes, FeatureType.DOCUMENT.value, transversalState)

        message = get_upload_error_message(uploadResult)
        if not message == "":
            return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=uploadResult.status, message=message))

        document = Document(documentId="", filename=file_name, url=uploadResult.url, size=0)
        register_response = await anyio.to_thread.run_sync(_call_sync_registerDocument, document, transversalState)
        registeredDocumentContentResult = RegisteredDocumentContentResult.model_validate(register_response.json())
        if not registeredDocumentContentResult.statusInfo.status == "OK": 
            return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=-1, message="The upload process failed."))
            
        documentUploadResponseMCP = DocumentUploadResponseMCP(documentId=registeredDocumentContentResult.document.documentId, uploadStatusMCP=UploadStatusMCP(status="success", statusCode=1, message=""))
        return documentUploadResponseMCP

    except Exception as e:
        return DocumentUploadResponseMCP(documentId="", uploadStatusMCP=UploadStatusMCP(status="failure", statusCode=-1, message=str(e)))

def get_upload_error_message(uploadResult:UploadResult):
    message = ""
    match uploadResult.status:
        case UploadStatusType.OK.value:
            message = ""
        case UploadStatusType.FOUND_INFECTED_FILE.value:
            message = "An infected file was detected. The file has been deleted."
        case UploadStatusType.SCAN_ERROR.value:
            message = "A problem was detected during the file scan. The file has been deleted."
        case UploadStatusType.FILE_FORMAT_ERROR.value:
            message = "This file format is not supported."
        case UploadStatusType.ORIGINAL_FILE_TRANSFER_ERROR.value:
            message = "File transfer failed."
        case UploadStatusType.CONVERT_ERROR.value:
            message = "File conversion failed."
        case UploadStatusType.CONVERT_FILE_TRANSFER_ERROR.value:
            message = "File transfer failed."
        case _:
            message = "The upload process failed."
    return message

async def upload(file_name:str, file_bytes:bytes, featureType:int, transversalState:str):

    # 1. 既存のPydanticモデルを組み立てる
    upload_context = UploadContentContext(featureType=featureType, url="")
    
    # 2. ヘッダー情報の取得（元コードのタプルバグを修正: 末尾のカンマを除去）
    headers = {"X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    
    # 3. 内部で自社REST APIを叩く
    content_type = None
    match featureType:
        case FeatureType.DOCUMENT.value:
            content_type = "application/pdf"
        case FeatureType.IMAGE.value:
            content_type = "application/octet-stream"
        case FeatureType.TABLE.value:
            content_type = None

    files = {"uploadfile": (file_name, file_bytes, content_type)}
    
    async with httpx.AsyncClient() as upload_client:
        host = f"{os.environ['TOPOSOID_FILE_UPLOAD_WEB_HOST']}:{os.environ['TOPOSOID_FILE_UPLOAD_WEB_PORT']}"
        upload_response = await upload_client.post(
            f"http://{host}/upload",
            data=upload_context.model_dump(),  # Pydanticモデルはdict化して渡す
            files=files,
            headers=headers
        )
    return UploadResult.model_validate(upload_response.json())
        

# 1. 実際の同期HTTP通信を行うロジックを、通常の関数（asyncなし）として外に切り出す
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


@mcp.tool()
async def get_document_registration_progress(
    document_id: str,
    headers: dict = CurrentHeaders()
    ) -> dict:
    """Retrieve the processing status of a document uploaded to Toposoid as a PDF file. Uploaded documents are processed by the Toposoid system, which breaks them down into individual paragraphs and registers them in the knowledge base. For large files, processing takes time; you can use this API to check the progress of the operation.
    
    Args:
        - document_id: The `documentId` returned in the response from the `upload_document` API.
        - headers: Request header information. This is automatically injected by the system, so the AI MUST NOT provide this argument.
    
    Returns:
        dict: A JSON object containing the analysis and registration results following the upload.
            - latest_state (str): The progress status of the document information registration identified by the documentId. The status is one of the following: `Under preparation.`, `Analysis is in progress.`, `Analysis completed.`, `Registration completed.`, `The process failed.`.
            - total_count (int): Total number of operations required for completion.
            - registered_count (int): Number of processed items.
    """
    host = f"{os.environ['TOPOSOID_CONTENTS_ADMIN_WEB_HOST']}:{os.environ['TOPOSOID_CONTENTS_ADMIN_WEB_PORT']}"
    urls = [
        f"http://{host}/getLatestDocumentAnalysisState",
        f"http://{host}/getTotalPropositionCount",
        f"http://{host}/getAnalyzedPropositionCount" 
    ]

    # 1. 各スレッドの結果を格納するためのリストを用意（スレッド数分のサイズ）
    results = [None] * len(urls)
    #transversalState = TransversalState(userId="oss-user", username="guest", roleId=0, csrfToken="").model_dump_json() 
    transversalState = headers["x_toposoid_transversal_state"]

    # 2. 各スレッドの戻り値を結果リストの正しい位置（index）に代入する非同期関数
    async def worker(index: int, url: str):
        # run_syncの戻り値（Responseオブジェクト）を待機してリストに格納
        response = await anyio.to_thread.run_sync(
            _call_sync_document_registration_progress_sub, 
            url, document_id, transversalState
        )
        # レスポンスが正常（200 OK）であればJSON（dict）に変換して格納
        if response.status_code == 200:
            results[index] = response.json()
        else:
            results[index] = {"error": f"HTTP {response.status_code}", "body": response.text}

    # 3. タスクグループで並行実行
    async with anyio.create_task_group() as tg:
        for i, url in enumerate(urls):
            tg.start_soon(worker, i, url)

    # 「async with」ブロックを抜けた時点で、すべてのスレッドの処理が完了し、resultsに結果が入っています
    
    latest_state_reponse = DocumentAnalysisResultHistoryRecord.model_validate(results[0][0])
    total_count_response = KnowledgeRegisterHistoryCount.model_validate(results[1])
    registered_count_response = KnowledgeRegisterHistoryCount.model_validate(results[2])

    # 4. 最後に1つのdictに整形して返却
    if latest_state_reponse.stateId < 1:
        latest_state = "Under preparation."
    if latest_state_reponse.stateId == 1:
        latest_state = "Registration completed."
    elif latest_state_reponse.stateId > 1 and latest_state_reponse.stateId < 5:
        latest_state = "Analysis is in progress."
    elif latest_state_reponse.stateId == 5:
        latest_state = "Analysis completed."
    else:
        latest_state = "The process failed."

    total_count = total_count_response.count
    registered_count = registered_count_response.count

    documentRegisterProgressResponseMCP = DocumentRegisterProgressResponseMCP(latestState=latest_state, totalCount=total_count, registeredCount=registered_count)

    return documentRegisterProgressResponseMCP

def _call_sync_document_registration_progress_sub(url: str, document_id: str, transversalState: str) -> httpx.Response:
    parameterObj = None
    headers = {"Content-Type": "application/json", "X_TOPOSOID_TRANSVERSAL_STATE": transversalState}
    
    if url.endswith("/getTotalPropositionCount") or url.endswith("/getAnalyzedPropositionCount"):
        parameterObj = KnowledgeRegisterHistoryCount(documentId=document_id, count=0)
    elif url.endswith("/getLatestDocumentAnalysisState"):
        parameterObj = DocumentAnalysisResultHistoryRecord(stateId=0, documentId=document_id, originalFilename="", totalSeparatedNumber=-1)
    else:
        raise Exception(f"Unsupported URL: {url}")
        
    with httpx.Client(timeout=timeout) as client:        
        register_response = client.post(
            url,
            json=parameterObj.model_dump(),
            headers=headers
        )            
        return register_response
'''
